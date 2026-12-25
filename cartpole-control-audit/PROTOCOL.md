# Frozen cart–pole robustness test

Compare cascaded PID and LQR balance control on the same nonlinear rigid-rod cart–pole. Both use the same energy-based swing-up, measurement noise, force constraint, rail, and balance handoff. The initial state is just off hanging. The target is upright and centered.

**Simulation.** Integrate a uniform pole, horizontal cart, linear drag, actuator lag and optional command delay. The integration and control step is 0.01 seconds for 12 seconds. Clip commanded force at 14 N. Both policies share a braking override when an outward-moving cart would exceed 0.92 m at a nominal 4 m/s² stop. Treat a cart reaching either 1.1 m rail limit as a failed run. No estimates or physical hardware measurements enter this experiment.

**Outcome.** A success must avoid the rail and spend the entire final two seconds within 8° of upright, 0.30 m of track center, 0.35 m/s cart velocity, and 0.65 rad/s angular velocity. Track joint successful time, pole angular error, and rail contacts descriptively.

**Randomized pairs.** Use seeds 100–123 for development and 500–579 for testing, separately for nominal variation, mechanical shift, and latency shift. Both controllers receive the same state initialization, model parameters, and pre-generated sensor error sequences on each paired seed. Development can choose shared swing-up gains and fixed controller gains from small documented grids. Freeze all choices before opening held-out scores.

**Cohorts.** Nominal varies cart mass, pole mass and length, drag and actuator time constant near nominal. Mechanical shift uses heavier cart and rod, longer pole and higher friction. Latency shift uses nominal mechanics with extra command delay and stronger encoder noise. All three cohorts begin from comparable hanging offsets and small angular velocity variation, and receive a fixed signed force disturbance around 8 seconds.

**Win rule.** Report all three cohorts and the pooled success difference with a paired bootstrap. The better controller wins if pooled success exceeds the other by at least 10 percentage points, the interval excludes zero, and it does not incur more rail contacts overall. Results refer to the simulator and these parameter bands.
