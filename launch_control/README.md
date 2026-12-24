# Maestro Launch Control

A rocket launch you can sabotage. [Orkes Conductor](https://orkes.io) runs the mission from the weather check to orbit, and a crew of six consoles does the work. Each console is a separate process with an **Unplug** button that sends it a real `kill -9`.

Unplug the flight computer while it is flying the rocket. About five seconds later the other one takes over from the last recorded state, and the flight ends exactly as it would have without you.

![A finished mission: the payload in orbit, the booster on its ship, and two takeovers in the log](docs/orbit.png)

## Run it

You need Python 3.10+ and an Orkes Conductor cluster, with an application key that has the Worker and Metadata API roles.

```bash
cp .env.example .env            # at the repository root: server URL, key and secret
./launch_control/start.sh       # sets up, registers the workflows, starts the app and the consoles
```

The page opens in your browser, at <http://localhost:8020>. The card over the rocket always shows what you can do next. A mission takes about a minute and a half. `./start.sh --reset` removes earlier missions first, and `PORT=9020 ./start.sh` uses another port.

## Things to try

| Do this | What happens | In Orkes |
|---|---|---|
| Start a mission | Orkes reads the live weather at six real launch sites and picks the calmest. The sky on the page is lit by the real position of the sun there. | `pad_weather` (HTTP) and `pick_pad` (INLINE) |
| Watch the grey curves | Eight whole missions are flown at once to find the best angle. | A dynamic fork, `try_trajectories` |
| Wait before you click **Launch** | The mission waits for you as long as you like, even with the app stopped. | `director_decision` (WAIT) |
| Tick *An engine fails at the last second* | The launch stops. Click **Fix the engine**, watch the crew replace the igniter, then **Continue the launch**. The same mission counts down again. | `count_loop`: a loop with two WAIT tasks and `launch_repair_engine` between them |
| Click **Call it off** | The tanks are drained in reverse order and the pad is opened again. | The `launch_safing` sub-workflow |
| **Unplug a flight computer** while it has the rocket | The other one takes the segment over. The takeover gets a white outline under the flight path. | The task times out, and its next attempt has a different worker |
| Unplug **both** computers | The rocket freezes where it was last recorded. Plug one in, and it flies on. | The task stays scheduled until a worker asks for it |
| Unplug **Propulsion** during the count | The count starts over from T-10 when it returns. | `countdown` |
| Unplug **Propulsion** while fuelling | Fuelling carries on from the level it had reached. | The task's output so far is kept |
| Kill the whole app in mid-flight, then start it again | The page comes back to the same mission, which carries on. | There is nothing else to restore |
| Load 20 tonnes | The flight computers refuse: no trajectory reaches orbit. | `tally` returns `SCRUB` |
| Tick *An engine dies in the air* | Guidance burns longer and still makes orbit. The booster falls short of its ship. | |
| Click a past mission | It replays from the finished execution. | |

![The crew fixing engine 5 after the launch was stopped](docs/repair.png)

## How it works

```
launch_mission
  weather at six pads -> pick a pad -> 8 trajectories in parallel -> pick the best
  -> fuel two tanks and send the ship, in parallel
  -> ask all five stations  (loop: on a hold, wait 8 seconds and ask again)
  -> wait for you to say launch
  -> count down  (loop: on an engine fault, wait for you, repair it, wait for you, count again)
  -> launch_flight                         or, if it was called off, launch_safing
       first stage, 20 seconds at a time
       then in parallel: second stage to orbit | booster back to the ship
       deploy the payload
```

**Flying in segments.** The flight is a loop of tasks, each covering 20 seconds. A task takes the rocket's state (position, velocity, propellant, guidance), flies on, and returns the new state. The physics is deterministic and the consoles remember nothing, so it doesn't matter which one flies the next segment.

**Noticing a dead console.** `launch_fly_ascent` has a response timeout of 4 seconds. A segment takes about 2, so a silent worker is a lost one, and Conductor hands the task to the next worker that asks.

**Where the state lives.** After each segment, `SET_VARIABLE` stores the state in a workflow variable, and the next segment reads it from there. It must not read the previous output of the *same* task: inputs are evaluated again on a retry, so the retried task would see its own failed attempt, which is empty.

**No database.** The page is built entirely from the execution, including the log, the telemetry and the takeovers. See `app/mission.py`.

**The physics** (`consoles/physics.py`) has a rotating round Earth, the 1976 standard atmosphere and drag that depends on Mach number. The second stage uses Powered Explicit Guidance, and the booster makes an entry burn and a landing burn. Flight runs at about ten times real speed. The vehicle is fictional and its numbers are typical for its size. It is a point-mass model in a single plane, made for this demo and not for planning launches. Weather decides the pad and the go/no-go, but wind doesn't push the rocket.

## Folders

```
workflows/     three workflows, the task definitions, and the small JavaScript decisions in js/
consoles/      physics.py, stations.py (what each console does), run.py (one console = one process)
app/           web app: control_room.py (starts and kills consoles), mission.py (execution -> page), static/
scripts/       register, check_setup, reset_demo, smoke_test
tests/         physics tests, no Conductor needed
```

To run a console on another machine, use `python -m consoles.run computer-b` from this folder with the same `.env`. The page shows only the consoles it started itself, but Orkes gives work to all of them.

If several people play on one cluster, each sets a `LAUNCH_DOMAIN` of their own, such as `LAUNCH_DOMAIN=ana ./launch_control/start.sh`. Otherwise their consoles share the same work.

## Tests

```bash
python -m pytest launch_control/tests             # physics (needs pytest)
python launch_control/scripts/smoke_test.py       # six real missions against the running app
```

The smoke test kills a flight computer and the recovery console in mid-flight, then calculates the same flight in one go. Both final states must be identical.

Weather data by [Open-Meteo](https://open-meteo.com/) (CC BY 4.0).
