// SPDX-License-Identifier: GPL-2.0-only
/*
 * Raspberry Pi PIO PWM.
 *
 * Copyright (C) 2024 Raspberry Pi Ltd.
 *
 * Author: Phil Elwell (phil@raspberrypi.com)
 *
 * Based on the pwm-rp1 driver by:
 *   Naushir Patuck <naush@raspberrypi.com>
 * and on the pwm-gpio driver by:
 *   Vincent Whitchurch <vincent.whitchurch@axis.com>
 */

#include <linux/err.h>
#include <linux/gpio/consumer.h>
#include <linux/ktime.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include <linux/pio_rp1.h>
#include <linux/platform_device.h>
#include <linux/pwm.h>

#define PWM_PIO_RP1_OUTPUT_UNKNOWN	((u8)~0)

struct pwm_pio_rp1 {
	struct device *dev;
	struct gpio_desc *gpiod;
	struct mutex mutex;
	PIO pio;
	pio_sm_config config;
	uint sm;
	uint offset;
	uint gpio;
	uint32_t resolution_ns;
	uint32_t period;		/* In SM cycles */
	uint32_t duty_cycle;		/* In SM cycles */
	u64 period_ns;
	u64 level_pending_until_ns;
	enum pwm_polarity polarity;
	u8 output_override;
	bool enabled;
	bool sm_enabled;
};

/* Generated from pwm.pio by pioasm */
#define pwm_wrap_target 0
#define pwm_wrap 6
#define pwm_loop_ticks 3

static const uint16_t pwm_program_instructions[] = {
		//     .wrap_target
	0x9080, //  0: pull   noblock         side 0
	0xa027, //  1: mov    x, osr
	0xa046, //  2: mov    y, isr
	0x00a5, //  3: jmp    x != y, 5
	0x1806, //  4: jmp    6               side 1
	0xa042, //  5: nop
	0x0083, //  6: jmp    y--, 3
		//     .wrap
};

static const struct pio_program pwm_program = {
	.instructions = pwm_program_instructions,
	.length = 7,
	.origin = -1,
};

static bool pwm_pio_latest_level_wins = true;
module_param_named(latest_level_wins, pwm_pio_latest_level_wins, bool, 0644);
MODULE_PARM_DESC(latest_level_wins,
		 "Drop queued duty updates so the latest PWM level takes effect on the next period");

static bool pwm_pio_restart_on_reconfig = true;
module_param_named(restart_on_reconfig, pwm_pio_restart_on_reconfig, bool, 0644);
MODULE_PARM_DESC(restart_on_reconfig,
		 "Reinitialize the PIO state machine on enable and period changes for deterministic latency");

static inline pio_sm_config pwm_program_get_default_config(uint offset)
{
	pio_sm_config c = pio_get_default_sm_config();

	sm_config_set_wrap(&c, offset + pwm_wrap_target, offset + pwm_wrap);
	sm_config_set_sideset(&c, 2, true, false);
	sm_config_set_fifo_join(&c, PIO_FIFO_JOIN_TX);
	return c;
}

static inline int pwm_program_init(struct pwm_pio_rp1 *ppwm)
{
	int ret;

	ret = pio_gpio_init(ppwm->pio, ppwm->gpio);
	if (ret < 0)
		return ret;

	ret = pio_sm_set_consecutive_pindirs(ppwm->pio, ppwm->sm, ppwm->gpio, 1, true);
	if (ret < 0)
		return ret;

	ppwm->config = pwm_program_get_default_config(ppwm->offset);
	sm_config_set_sideset_pins(&ppwm->config, ppwm->gpio);

	return pio_sm_init(ppwm->pio, ppwm->sm, ppwm->offset, &ppwm->config);
}

/* Write `period` to the input shift register - must be disabled */
static int pio_pwm_set_period(PIO pio, uint sm, uint32_t period)
{
	int ret;

	ret = pio_sm_put_blocking(pio, sm, period - 1);
	if (ret < 0)
		return ret;
	ret = pio_sm_exec(pio, sm, pio_encode_pull(false, false));
	if (ret < 0)
		return ret;
	return pio_sm_exec(pio, sm, pio_encode_mov(pio_isr, pio_osr));
}

static inline bool pio_pwm_set_level_would_block(int ret)
{
	return ret == -EAGAIN || ret == -EBUSY || ret == -ENOSPC;
}

/*
 * Queue `level` to TX FIFO. The state machine copies it into X at the start of
 * the next PWM cycle. Because the X/Y compare is inclusive, a duty of N SM
 * cycles must be encoded as level N - 1.
 */
static int pio_pwm_set_level_fast(PIO pio, uint sm, uint32_t level)
{
	int ret;

	ret = pio_sm_put(pio, sm, level);
	if (!pio_pwm_set_level_would_block(ret))
		return ret;

	return pio_sm_put_blocking(pio, sm, level);
}

static int pwm_pio_rp1_set_output_level(struct pwm_pio_rp1 *ppwm,
					enum pwm_polarity polarity,
					bool force_active)
{
	uint value;
	int ret;

	if (force_active)
		value = (polarity == PWM_POLARITY_INVERSED) ?
			GPIO_OVERRIDE_LOW : GPIO_OVERRIDE_HIGH;
	else
		value = (polarity == PWM_POLARITY_INVERSED) ?
			GPIO_OVERRIDE_HIGH : GPIO_OVERRIDE_LOW;

	if (ppwm->output_override == value)
		return 0;

	ret = pio_gpio_set_outover(ppwm->pio, ppwm->gpio, value);
	if (!ret)
		ppwm->output_override = value;

	return ret;
}

static int pwm_pio_rp1_set_output_pwm(struct pwm_pio_rp1 *ppwm,
				      enum pwm_polarity polarity)
{
	uint value = (polarity == PWM_POLARITY_INVERSED) ?
		GPIO_OVERRIDE_INVERT : GPIO_OVERRIDE_NORMAL;
	int ret;

	if (ppwm->output_override == value)
		return 0;

	ret = pio_gpio_set_outover(ppwm->pio, ppwm->gpio, value);
	if (!ret)
		ppwm->output_override = value;

	return ret;
}

static inline void pwm_pio_rp1_clear_level_pending(struct pwm_pio_rp1 *ppwm)
{
	ppwm->level_pending_until_ns = 0;
}

/*
 * A queued duty update is consumed by the PIO state machine within one PWM
 * period. If that deadline has passed then the TX FIFO no longer needs
 * flushing to preserve latest-level-wins semantics.
 */
static inline bool pwm_pio_rp1_level_pending(struct pwm_pio_rp1 *ppwm)
{
	return ppwm->level_pending_until_ns &&
		ktime_get_mono_fast_ns() < ppwm->level_pending_until_ns;
}

static inline void pwm_pio_rp1_note_level_queued(struct pwm_pio_rp1 *ppwm)
{
	ppwm->level_pending_until_ns = ktime_get_mono_fast_ns() + ppwm->period_ns;
}

static int pwm_pio_rp1_clear_level_queue(struct pwm_pio_rp1 *ppwm)
{
	int ret;

	ret = pio_sm_clear_fifos(ppwm->pio, ppwm->sm);
	if (ret < 0)
		return ret;

	pwm_pio_rp1_clear_level_pending(ppwm);
	return 0;
}

/*
 * Latest-level-wins mode should never wait behind stale duty updates. If the
 * TX FIFO is unexpectedly full, discard queued levels and retry once.
 */
static int pwm_pio_rp1_queue_level(struct pwm_pio_rp1 *ppwm, uint32_t level,
				   bool drop_stale)
{
	int ret;

	if (drop_stale && pwm_pio_rp1_level_pending(ppwm)) {
		ret = pwm_pio_rp1_clear_level_queue(ppwm);
		if (ret < 0)
			return ret;
	}

	ret = pio_pwm_set_level_fast(ppwm->pio, ppwm->sm, level);
	if (ret >= 0) {
		pwm_pio_rp1_note_level_queued(ppwm);
		return 0;
	}

	if (!drop_stale || !pio_pwm_set_level_would_block(ret))
		return ret;

	ret = pwm_pio_rp1_clear_level_queue(ppwm);
	if (ret < 0)
		return ret;

	ret = pio_sm_put(ppwm->pio, ppwm->sm, level);
	if (!ret) {
		pwm_pio_rp1_note_level_queued(ppwm);
		return 0;
	}

	if (!pio_pwm_set_level_would_block(ret))
		return ret;

	ret = pio_sm_put_blocking(ppwm->pio, ppwm->sm, level);
	if (ret < 0)
		return ret;

	pwm_pio_rp1_note_level_queued(ppwm);
	return 0;
}

static int pwm_pio_rp1_reinit(struct pwm_pio_rp1 *ppwm)
{
	int ret;

	if (ppwm->sm_enabled) {
		ret = pio_sm_set_enabled(ppwm->pio, ppwm->sm, false);
		if (ret < 0)
			return ret;

		ppwm->sm_enabled = false;
	}

	ret = pwm_pio_rp1_clear_level_queue(ppwm);
	if (ret < 0)
		return ret;

	if (!pwm_pio_restart_on_reconfig)
		return 0;

	return pio_sm_init(ppwm->pio, ppwm->sm, ppwm->offset, &ppwm->config);
}

static int pwm_pio_rp1_apply(struct pwm_chip *chip, struct pwm_device *pwm,
			  const struct pwm_state *state)
{
	struct pwm_pio_rp1 *ppwm = pwmchip_get_drvdata(chip);
	uint32_t new_duty_cycle;
	uint32_t new_period;
	bool bypass_inactive;
	bool bypass_active;
	int ret = 0;

	new_period = DIV_ROUND_CLOSEST(state->period, ppwm->resolution_ns);
	if (new_period < 2)
		new_period = 2;
	new_duty_cycle = DIV_ROUND_CLOSEST(state->duty_cycle, ppwm->resolution_ns);
	if (new_duty_cycle > new_period)
		new_duty_cycle = new_period;

	bypass_inactive = !state->enabled || !new_duty_cycle;
	bypass_active = state->enabled && (new_duty_cycle == new_period);

	mutex_lock(&ppwm->mutex);

	if (state->enabled == ppwm->enabled &&
	    new_period == ppwm->period &&
	    new_duty_cycle == ppwm->duty_cycle &&
	    state->polarity == ppwm->polarity)
		goto out_unlock;

	if (bypass_inactive || bypass_active) {
		if (ppwm->sm_enabled) {
			ret = pwm_pio_rp1_reinit(ppwm);
			if (ret < 0)
				goto out_unlock;
		}

		ret = pwm_pio_rp1_set_output_level(ppwm, state->polarity,
						   bypass_active);
		if (ret < 0)
			goto out_unlock;
	} else if (!ppwm->sm_enabled || new_period != ppwm->period) {
		ret = pwm_pio_rp1_reinit(ppwm);
		if (ret < 0)
			goto out_unlock;

		ret = pio_pwm_set_period(ppwm->pio, ppwm->sm, new_period);
		if (ret < 0)
			goto out_unlock;

		ppwm->period_ns = (u64)new_period * ppwm->resolution_ns;

		ret = pwm_pio_rp1_queue_level(ppwm, new_duty_cycle - 1, false);
		if (ret < 0)
			goto out_unlock;

		ret = pwm_pio_rp1_set_output_pwm(ppwm, state->polarity);
		if (ret < 0)
			goto out_unlock;

		ret = pio_sm_set_enabled(ppwm->pio, ppwm->sm, true);
		if (ret < 0)
			goto out_unlock;

		ppwm->sm_enabled = true;
	} else {
		if (state->polarity != ppwm->polarity) {
			ret = pwm_pio_rp1_set_output_pwm(ppwm, state->polarity);
			if (ret < 0)
				goto out_unlock;
		}

		if (new_duty_cycle != ppwm->duty_cycle) {
			ret = pwm_pio_rp1_queue_level(ppwm, new_duty_cycle - 1,
						      pwm_pio_latest_level_wins);
			if (ret < 0)
				goto out_unlock;
		}
	}

	ppwm->enabled = state->enabled;
	ppwm->period = new_period;
	ppwm->duty_cycle = new_duty_cycle;
	ppwm->period_ns = (u64)new_period * ppwm->resolution_ns;
	ppwm->polarity = state->polarity;

out_unlock:
	mutex_unlock(&ppwm->mutex);

	return ret;
}

static int pwm_pio_rp1_get_state(struct pwm_chip *chip, struct pwm_device *pwm,
				 struct pwm_state *state)
{
	struct pwm_pio_rp1 *ppwm = pwmchip_get_drvdata(chip);

	state->enabled = ppwm->enabled;
	state->polarity = ppwm->polarity;
	state->period = (u64)ppwm->period * ppwm->resolution_ns;
	state->duty_cycle = (u64)ppwm->duty_cycle * ppwm->resolution_ns;

	return 0;
}

static const struct pwm_ops pwm_pio_rp1_ops = {
	.apply = pwm_pio_rp1_apply,
	.get_state = pwm_pio_rp1_get_state,
};

static int pwm_pio_rp1_probe(struct platform_device *pdev)
{
	struct device_node *np = pdev->dev.of_node;
	struct of_phandle_args of_args = { 0 };
	struct device *dev = &pdev->dev;
	struct pwm_pio_rp1 *ppwm;
	struct pwm_chip *chip;
	bool is_rp1;
	int ret;

	chip = devm_pwmchip_alloc(dev, 1, sizeof(*ppwm));
	if (IS_ERR(chip))
		return PTR_ERR(chip);

	ppwm = pwmchip_get_drvdata(chip);

	mutex_init(&ppwm->mutex);

	ppwm->gpiod = devm_gpiod_get(dev, NULL, GPIOD_ASIS);
	/* Need to check that this is an RP1 GPIO in the first bank, and retrieve the offset */
	/* Unfortunately I think this has to be done by parsing the gpios property */
	if (IS_ERR(ppwm->gpiod))
		return dev_err_probe(dev, PTR_ERR(ppwm->gpiod),
				     "could not get a gpio\n");

	/* This really shouldn't fail, given that we have a gpiod */
	if (of_parse_phandle_with_args(np, "gpios", "#gpio-cells", 0, &of_args))
		return dev_err_probe(dev, -EINVAL,
				     "can't find gpio declaration\n");

	is_rp1 = of_device_is_compatible(of_args.np, "raspberrypi,rp1-gpio");
	of_node_put(of_args.np);
	if (!is_rp1 || of_args.args_count != 2)
		return dev_err_probe(dev, -EINVAL,
				     "not an RP1 gpio\n");

	ppwm->gpio = of_args.args[0];

	ppwm->pio = pio_open();
	if (IS_ERR(ppwm->pio))
		return dev_err_probe(dev, PTR_ERR(ppwm->pio),
				     "%pfw: could not open PIO\n",
				     dev_fwnode(dev));

	ppwm->sm = pio_claim_unused_sm(ppwm->pio, false);
	if ((int)ppwm->sm < 0) {
		pio_close(ppwm->pio);
		return dev_err_probe(dev, -EBUSY,
				     "%pfw: no free PIO SM\n",
				     dev_fwnode(dev));
	}

	ppwm->offset = pio_add_program(ppwm->pio, &pwm_program);
	if (ppwm->offset == PIO_ORIGIN_ANY) {
		pio_close(ppwm->pio);
		return dev_err_probe(dev, -EBUSY,
				     "%pfw: not enough PIO program space\n",
				     dev_fwnode(dev));
	}

	ret = pwm_program_init(ppwm);
	if (ret < 0) {
		pio_close(ppwm->pio);
		return dev_err_probe(dev, ret,
				     "%pfw: could not initialize PIO PWM\n",
				     dev_fwnode(dev));
	}

	ppwm->resolution_ns = (1000u * 1000 * 1000 * pwm_loop_ticks) / clock_get_hz(clk_sys);
	ppwm->output_override = PWM_PIO_RP1_OUTPUT_UNKNOWN;

	chip->ops = &pwm_pio_rp1_ops;
	chip->atomic = false;
	chip->npwm = 1;

	platform_set_drvdata(pdev, ppwm);

	return devm_pwmchip_add(dev, chip);
}

static void pwm_pio_rp1_remove(struct platform_device *pdev)
{
	struct pwm_pio_rp1 *ppwm = platform_get_drvdata(pdev);

	pio_close(ppwm->pio);
}

static const struct of_device_id pwm_pio_rp1_dt_ids[] = {
	{ .compatible = "raspberrypi,pwm-pio-rp1" },
	{ /* sentinel */ }
};
MODULE_DEVICE_TABLE(of, pwm_pio_rp1_dt_ids);

static struct platform_driver pwm_pio_rp1_driver = {
	.driver = {
		.name = "pwm-pio-rp1",
		.of_match_table = pwm_pio_rp1_dt_ids,
	},
	.probe = pwm_pio_rp1_probe,
	.remove_new = pwm_pio_rp1_remove,
};
module_platform_driver(pwm_pio_rp1_driver);

MODULE_DESCRIPTION("PWM PIO RP1 driver");
MODULE_AUTHOR("Phil Elwell");
MODULE_LICENSE("GPL");
