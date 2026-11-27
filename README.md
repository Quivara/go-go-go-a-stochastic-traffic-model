# Stochastic Travel-Time Model

This project compares two route scenarios with the same tested Python traffic model. The sample routes and delay probabilities are **illustrative**. The optional map lookup supplies route distance and candidate traffic-control counts; it does not supply measured waiting times. Do not describe the outputs as validated real travel times.

## Assumed delay probabilities

| Outcome | Stop-sign delay | Traffic-light delay | Assumed probability |
| --- | ---: | ---: | ---: |
| Short | 10 seconds | 10 seconds | 25% |
| Middle | 30 seconds | 45 seconds | 50% |
| Long | 60 seconds | 90 seconds | 25% |

These probabilities are chosen for an illustrative low/middle/high simulation, with the middle outcome given the largest weight. They were **not** measured locally or obtained from a map API. Each type totals 100%. The fixed baseline uses the probability-weighted delays: 32.5 seconds per stop sign and 47.5 seconds per traffic light. The stochastic model samples one outcome independently for each control on each simulated trip. These assumptions should be stated in the paper and video, and replaced if observations become available.

## Run in VS Code

Keep `app.py`, `adapters.py`, `philippines_traffic_controls.sqlite3`, and `requirements.txt` in the project root. Keep the rest of the Python modules and tests in `models/`, and the interface files and portrait in `assets/` as provided. On the Trips screen, select **Load sample routes** to fill both options together, or enter two routes manually. **Clear inputs** empties both route cards. Enter zero when a route has no lights or no stop signs.

In the terminal opened in that folder:

```powershell
py -m pip install -r requirements.txt
py -m streamlit run app.py
```

If `py` is unavailable, use `python` in its place. Select your installed Python environment in VS Code. The map lookup requires internet for place search and routing; the traffic-control database is local. If a service finds only one route, keep the second scenario illustrative or provide separately supported inputs—do not invent a second mapped route.

## Demonstration and paper

Show the scenario inputs, the assumed stop-sign and light delay tables, the fixed baseline, stochastic comparison, and the speed sensitivity table. The two scenarios should use the same inputs and assumptions stated in the paper. Check that 10 km at 60 km/h with no controls takes 10 minutes and adding a fixed 30-second stop takes 10.5 minutes.

The simulator uses illustrative delay probabilities. Give the same assumptions in the paper and video. Map lookup supplies candidate control locations and counts. Travel-time estimates have not been validated against actual trips.

To run the existing model and adapter tests in the project folder:

```powershell
py -m unittest models.test_traffic_model models.test_adapters
```

To run the optional live map check with internet access, use `py -m models.test_map`.
