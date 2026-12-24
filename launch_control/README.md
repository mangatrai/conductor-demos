# Maestro Launch Control

**What happens when you give Claude free will to build anything, using Conductor?**

This demo is the result: Claude's free will, plus what it knows about me. This was the whole prompt:

> why don't you use my tokens and build, create, develop, make whatever you want? only condition it should use orkes conductor. rest you do whatever.

Claude chose the idea, a rocket launch, and built it. 

[![Watch the video: a rocket launch you can sabotage](docs/video.png)](https://youtu.be/nUejrRI9C_o)

**[Watch it on YouTube](https://youtu.be/nUejrRI9C_o)** (2 min 30)

## What it is

A rocket launch you can sabotage. [Orkes Conductor](https://orkes.io) runs the mission, from the weather check to orbit, and a crew of six programs does the work. Every one of them has an **Unplug** button that stops it with a real `kill -9`.

Unplug the flight computer while it is flying the rocket. About five seconds later the other one takes over from the last recorded state, and the flight ends exactly as it would have without you.

![A finished mission: the payload in orbit, the booster on its ship, and the takeovers in the log](docs/orbit.png)

- [What it proves](#what-it-proves)
- [Set it up](#set-it-up)
- [Your first flight](#your-first-flight)
- [Scenarios to play](#scenarios-to-play)
- [Orkes features it uses](#orkes-features-it-uses)
- [How it works](#how-it-works)
- [If something goes wrong](#if-something-goes-wrong)

## What it proves

A rocket launch is a stand-in for any process that takes many steps and must not lose its place: an order, a payment, a loan application. Every way of breaking it shows something Orkes does, so that you don't have to build it.

| You do this | It proves | Orkes feature | Without it, you would build |
|---|---|---|---|
| [Unplug the computer that is flying](#1-unplug-the-flight-computer) | A crash in the middle of a job doesn't lose the job | **Automatic failover:** timeouts and retries | Health checks, and code that hands the work to another server |
| [Unplug both computers](#2-unplug-both-flight-computers), or [stop the whole game](#6-let-it-wait-or-stop-the-whole-game) | The process outlives the programs that run it | **Durable execution:** every finished step is saved | A database of who had got how far, and code to pick up from there |
| [Fix the engine and carry on](#4-fix-an-engine-at-the-last-second) | A problem doesn't mean starting over. The tanks stay full, and only the countdown runs again. | **Human in the loop:** the workflow waits for a decision, then loops back | A status table, an approval screen, and code to resume from the right step |
| [Call it off](#5-call-it-off) | Work that is already done gets undone, in the right order | **Compensation:** a sub-workflow that reverses the preparation | Clean-up scripts, and a way to know what needs cleaning up |
| [Unplug Recovery](#3-unplug-recovery) | One stuck part doesn't stop the others | **Parallel branches:** fork and join | Threads or queues, and code that waits for all of them |
| Replay a past mission | You can see what happened, when, and who did it | **Execution history** | Logging and tracing across every program |

## Set it up

You need:

- macOS or Linux (on Windows, use WSL)
- Python 3.10 or newer
- an Orkes Conductor cluster. The free [Developer Edition](https://developer.orkescloud.com) works for trying things out.

**1. Get the code.**

```bash
git clone https://github.com/mangatrai/conductor-demos.git
cd conductor-demos
```

**2. Create an access key in Orkes.** Open **Access Control > Applications**, create an application, and give it the **Worker** and **Metadata API** roles. Then choose **Create access key**, and copy the key id and the secret. The secret is shown only once.

**3. Put the key in `.env`.**

```bash
cp .env.example .env
```

Fill in these three lines. The other lines belong to other demos in this repository.

```bash
CONDUCTOR_SERVER_URL=https://<your-cluster>/api     # must end with /api
CONDUCTOR_AUTH_KEY=<key id>
CONDUCTOR_AUTH_SECRET=<key secret>
```

**4. Start it.**

```bash
./launch_control/start.sh
```

This installs what is needed into a virtual environment, checks the connection, registers the workflows, and starts the app and the crew. The page opens in your browser, at <http://localhost:8020>. Keep the terminal open while you play.

| To do this | Run this |
|---|---|
| Stop | Ctrl+C in the terminal. A mission under way waits for you and carries on when you start again. |
| Remove **all** missions of this demo from the cluster, then start | `./launch_control/start.sh --reset` |
| Use another port | `PORT=9020 ./launch_control/start.sh` |
| Share a cluster with other players | `LAUNCH_DOMAIN=ana ./launch_control/start.sh`, with a different name for each player. Otherwise your crews take each other's work. |

## Your first flight

A mission takes about a minute and a half.

1. Click **Start the mission**. Orkes checks the weather at six real launch sites, picks one, tries eight ways up, and fills the tanks.

   ![The page before launch: your crew on the left, the rocket in the middle, and the mission settings on the right](docs/setup.png)

2. When everyone is ready, the panel on the right asks you. Click **Launch**.

   ![Every station says go, and the mission waits for you to click Launch](docs/question.png)

3. On the way up, look at **Your crew** on the left. One flight computer says *Flying the rocket now*. Click **Unplug** next to it.
4. The line under the clock says *No signal from the rocket*. After about five seconds the other computer has it, and the flight goes on.
5. At the end, click **Mission in Orkes** or **Flight in Orkes** at the top right, to see the same mission as a workflow.

**Where to look**

| Part of the page | What it shows |
|---|---|
| Your crew (left) | Who is doing what, with a button to unplug or plug in each one |
| Right-hand panel | What is happening now, any question for you, and a suggestion under **Try this** |
| What happened so far | The log. Takeovers are highlighted. |
| Flight path | The eight tries in grey, and your flight in colour. Under it, who flew each 20 seconds. A white outline marks a takeover. |
| Past missions | Click one to watch it again |

## Scenarios to play

Each one shows something that Orkes does for you.

### 1. Unplug the flight computer

**Do:** during the flight, unplug the computer that says *Flying the rocket now*.<br>
**See:** the other computer takes over in about five seconds. Nothing is flown twice or skipped. If nothing seems to happen, the computer had just finished its 20 seconds, and the other one simply took the next. Plug it in and try again.<br>
**Shows:** automatic failover. Orkes notices that a program went silent, and gives its task to another one.<br>
**In Orkes:** the task `fly_boost` or `fly_orbit` has two attempts. The first one timed out, and the second was done by another worker.

![Flight computer A is unplugged, and flight computer B took over after 4.7 seconds](docs/takeover.png)

### 2. Unplug both flight computers

**Do:** unplug both. Wait as long as you like, then plug one back in.<br>
**See:** the rocket freezes where Orkes last recorded it, and then flies on from there.<br>
**Shows:** durable execution. The mission lives in Orkes and not in the programs, so it can wait with nobody there.<br>
**In Orkes:** the task stays *Scheduled* until a worker asks for it. The state of the rocket is in the workflow's variables.

![Both flight computers are unplugged, and the rocket waits at T+3:47](docs/waiting.png)

### 3. Unplug Recovery

**Do:** after the booster has separated, unplug **Recovery**. Plug it back in a few seconds later.<br>
**See:** the booster waits while the second stage keeps climbing. Then it lands on its ship.<br>
**Shows:** parallel branches. Each one runs, waits and recovers by itself.<br>
**In Orkes:** the two branches of the fork `split` don't wait for each other. Only `both_down` waits for both.

### 4. Fix an engine at the last second

**Do:** tick **An engine fails at the last second** and launch. When the count stops, click **Fix the engine**, and then **Continue the launch**.<br>
**See:** a crew drives up and replaces the part. The same mission counts down again and flies.<br>
**Shows:** human in the loop. The mission stops for your decision, and everything done so far stays done.<br>
**In Orkes:** `count_loop` ran twice. In the first round it waited for you at `repair_decision`, ran `repair_engine`, and waited again at `resume_decision`.

![The crew fixing engine 5 after the launch was stopped](docs/repair.png)

### 5. Call it off

**Do:** click **Call it off** at any question.<br>
**See:** the tanks are drained in reverse order, and the pad is opened again.<br>
**Shows:** compensation. Work that is already done gets undone, step by step.<br>
**In Orkes:** a different sub-workflow, `launch_safing`, undoes the preparation.

### 6. Let it wait, or stop the whole game

**Do:** when it asks you to launch, press Ctrl+C in the terminal. Start it again later. You can also do this in mid-flight.<br>
**See:** the same mission is there, with the same question or at the same place in the flight.<br>
**Shows:** durable execution. Stopping the app and the whole crew doesn't stop the mission.<br>
**In Orkes:** the mission stayed *Running* the whole time. The app keeps nothing itself.

### 7. Unplug Propulsion

**Do:** unplug **Propulsion** while it fills the tanks, and plug it back in. Then do it again during the countdown.<br>
**See:** the tanks fill up from the level they had reached. The countdown starts over from 10, because half a countdown is worth nothing.<br>
**Shows:** progress that survives a crash. Each task decides whether to carry on or start over.<br>
**In Orkes:** a task can report progress as it goes, and Orkes keeps it.

### 8. A boat sails too close

**Do:** tick **A boat sails too close**.<br>
**See:** Range safety says no-go. After eight seconds everyone is asked again, and the boat has gone.<br>
**Shows:** timers and loops. Orkes does the waiting, so no program has to sit and count.<br>
**In Orkes:** `poll_loop` ran twice, with the timer `hold` in between.

### 9. An engine dies in the air

**Do:** tick **An engine dies in the air**.<br>
**See:** the rocket burns longer on eight engines and still reaches orbit. The booster has too little propellant left for its ship, and comes down in the sea.<br>
**Shows:** one workflow for good days and bad days. Orkes runs the same steps, and the flight computers adapt.<br>
**In Orkes:** the same workflow with a different input.

### 10. Too heavy

**Do:** set the payload to 20 t.<br>
**See:** none of the eight tries reaches orbit, so the flight computers refuse. You are never asked to launch.<br>
**Shows:** decisions inside the workflow. It takes a different path when the answer is no.<br>
**In Orkes:** `tally` returns `SCRUB`, and `if_all_go` skips your question.

## Orkes features it uses

| Feature | What it does here | Where to find it | Scenario |
|---|---|---|---|
| Workers (SIMPLE tasks) | Each crew member is its own program that asks Orkes for work | `launch_*` task definitions, `consoles/` | all |
| Response timeouts and retries | Notice a program that died, and give its task to another | `launch_fly_ascent`: 4 seconds, 20 retries, no delay | 1, 2, 3 |
| Durable state (SET_VARIABLE) | Keeps the rocket's position, speed and propellant after each segment | `record_boost`, `record_orbit`, `record_booster` | 1, 2, 3, 6 |
| Wait for a person (WAIT) | Holds the mission until you answer | `director_decision`, `repair_decision`, `resume_decision` | 4, 5, 6 |
| Timer (WAIT with a duration) | Waits eight seconds before asking everyone again | `hold` | 8 |
| Loops (DO_WHILE) | Repeats the checks, the countdown and the flight segments | `poll_loop`, `count_loop`, `boost_loop`, `orbit_loop`, `return_loop` | 4, 8 |
| Dynamic fork | Flies eight tries at the same time, one task each | `try_trajectories` | all |
| Fork and join | Fuels two tanks and moves the ship together. Flies the second stage and the booster together. | `prepare_vehicle`, `go_no_go`, `split` | 3 |
| Decisions (SWITCH) | Launch, repair or call off | `if_all_go`, `if_approved`, `if_stopped`, `if_liftoff` | 4, 5, 10 |
| Sub-workflows | The flight, and undoing the preparation | `launch_flight`, `launch_safing` | 5 |
| Progress from long tasks | Tank levels and repair steps | `load_kerosene`, `load_oxygen`, `repair_engine` | 4, 7 |
| HTTP tasks without a worker | Reads the live weather | `pad_weather`, `weather_now` | all |
| Small scripts without a worker (INLINE) | Picks the pad and the best try, and counts the votes | `pick_pad`, `pick_trajectory`, `tally` | 10 |
| Task domains | Keeps players on one cluster apart | `LAUNCH_DOMAIN` | |
| Execution history | The whole page, including replays, is built from it | `app/mission.py` | all |

## How it works

```
launch_mission
  weather at six pads -> pick a pad -> 8 tries in parallel -> pick the best
  -> fuel two tanks and send the ship, in parallel
  -> ask all five stations  (loop: on a hold, wait 8 seconds and ask again)
  -> wait for you to say launch
  -> count down  (loop: on an engine fault, wait for you, repair it, wait for you, count again)
  -> launch_flight                         or, if it was called off, launch_safing
       first stage, 20 seconds at a time
       then in parallel: second stage to orbit | booster back to the ship
       deploy the payload
```

**Flying in segments.** The flight is a loop of tasks, each covering 20 seconds. A task takes the rocket's state (position, velocity, propellant, guidance), flies on, and returns the new state. The physics gives the same result every time and the programs remember nothing, so it doesn't matter who flies the next segment.

**Noticing a dead program.** A segment takes about 2 seconds, and `launch_fly_ascent` has a response timeout of 4. A program that stays silent for longer is taken for dead, and the task goes to the next one that asks. Conductor checks for this whenever something happens in the workflow, and otherwise about every 30 seconds. On the first stage nothing else happens, so the app asks for the check itself (`PUT /workflow/decide`). If the app is closed the takeover still happens, only later.

**Where the state lives.** After each segment, `SET_VARIABLE` stores the state in a workflow variable, and the next segment reads it from there. It must not read the previous output of the *same* task: inputs are evaluated again on a retry, so the retried task would see its own failed attempt, which is empty.

**The physics** (`consoles/physics.py`) has a rotating round Earth, the 1976 standard atmosphere and drag that depends on Mach number. The second stage uses Powered Explicit Guidance, and the booster makes an entry burn and a landing burn. Flight runs at about ten times real speed. The vehicle is fictional and its numbers are typical for its size. It is a point-mass model in a single plane, made for this demo and not for planning launches. Weather decides the pad and the go/no-go, but wind doesn't push the rocket.

### Folders

```
workflows/     three workflows, the task definitions, and the small scripts in js/
consoles/      physics.py, stations.py (what each crew member does), run.py (one crew member = one process)
app/           web app: control_room.py (starts and stops the crew), mission.py (execution -> page), static/
scripts/       register, check_setup, reset_demo, smoke_test
tests/         physics tests, no Conductor needed
```

### A crew member on another computer

Run this from the `launch_control` folder, with the same `.env` and Python packages:

```bash
python -m consoles.run computer-b
```

The page shows only the crew it started itself, but Orkes gives work to all of them.

### Tests

Use the Python that `start.sh` prints when it starts. The physics tests also need `pytest`.

```bash
python -m pytest launch_control/tests             # physics
python launch_control/scripts/smoke_test.py       # seven real missions against the running app
```

The smoke test kills programs in mid-flight, then calculates the same flight in one go. Both final states must be identical.

## If something goes wrong

| What you see | What to do |
|---|---|
| `missing CONDUCTOR_...` or `CONDUCTOR_SERVER_URL must end with /api` | Fix that line in `.env`, at the top of the repository |
| `Orkes refused the request` | Check the key and secret, and that the application has the Worker and Metadata API roles |
| `address already in use` | The game may already be running in another terminal. Otherwise use another port, as shown above. |
| *Everything waits for …* | That crew member is unplugged. Plug it back in on the left. |
| Your crew shows nobody working, but the mission moves on | Someone else is playing on the same cluster. Give each player a `LAUNCH_DOMAIN`. |
| `API error when getting token` once | Nothing. A connection was dropped and the next try works. If it keeps coming back, check your network and your key. |
| The terminal was closed in mid-flight | Start again. The mission carries on. |

Weather data by [Open-Meteo](https://open-meteo.com/) (CC BY 4.0).
