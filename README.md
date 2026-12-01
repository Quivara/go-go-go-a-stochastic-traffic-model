# Go! Go! Go? · A Traffic Simulator

Compare two driving routes by simulating how much time you might spend driving and waiting at traffic lights and stop signs. Use the built-in sample routes, enter your own, or look up two routes with the same start and destination.

**Live demo:** [Open the traffic simulator](https://go-go-go-a-stochastic-traffic-model.streamlit.app/)

<!-- traffic-screenshots:start -->
## Screenshots

Captured from the application using its built-in sample routes.

### Welcome screen

![Welcome screen](docs/screenshots/01-welcome.png)

The game-inspired welcome screen.

### Route comparison inputs

![Route comparison inputs](docs/screenshots/02-trip-inputs.png)

Two built-in sample routes with distance, speed, and traffic control counts.

### Simulation settings

![Simulation settings](docs/screenshots/03-simulation-settings.png)

Wait probabilities and the number of simulated trips.

### Time spread

![Time spread](docs/screenshots/04-time-spread.png)

Simulated travel time distributions and route averages.

### Trip breakdown

![Trip breakdown](docs/screenshots/05-trip-breakdown.png)

Driving time, waiting time, and summary statistics.

### Speed changes

![Speed changes](docs/screenshots/06-speed-changes.png)

Sensitivity of Option A to changes in assumed driving speed.

<!-- traffic-screenshots:end -->

## Run locally

Open the project folder in VS Code and run these commands in its terminal. Python 3.12 is the tested version.

```powershell
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Open the **Local URL** printed in the terminal. It is usually [http://localhost:8501](http://localhost:8501). If Windows recognizes `py` instead of `python`, use `py` in both commands.

## How to play

1. **Trips.** Press **Power on**, then **Start**. Choose **Load sample routes** for a quick demo or enter the distance, assumed driving speed, number of traffic lights, and number of stop signs for each option. Enter zero when a route has no controls of that type. **Clear inputs** empties both route cards.
2. **Map lookup.** For mapped routes, open **Find route**. Search for your start and destination, select both places, and click **Find routes**. If only Option A appears, click another road on the map to find Option B through that point. When both options appear, click **Use these two routes** and fill in your assumed speeds and any missing counts. Place search and routing need an internet connection.
3. **Simulation.** Set the number of trips and click **Run simulation**. Use the same inputs and random seed in **Advanced settings** to reproduce the results.
4. **Results.** Compare the average times. **Time spread** shows how much trip times vary, **Trip breakdown** shows driving time and simulated waits, and **Speed changes** shows how a different assumed speed affects Option A.

The **?** button opens the in-app guide. The **Music** button controls the background track.

## Model assumptions

Driving time comes from distance and assumed speed. On each simulated trip, the model independently samples a wait for every entered stop sign and traffic light.

| Outcome | Stop sign | Traffic light | Probability |
| --- | ---: | ---: | ---: |
| Short | 10 seconds | 10 seconds | 25% |
| Middle | 30 seconds | 45 seconds | 50% |
| Long | 60 seconds | 90 seconds | 25% |

The fixed baseline uses the probability-weighted averages of 32.5 seconds per stop sign and 47.5 seconds per traffic light. These are illustrative assumptions. Map lookup supplies distances and candidate control counts from mapped data. The app estimates travel times under the chosen settings, and those estimates have yet to be validated against actual trips.

## Publish on Streamlit Community Cloud

1. Open **Source Control** in VS Code. Initialize a repository if needed, review and stage the project files, then make your first commit. Leave out local files such as `__pycache__/`, `.venv/`, and `.env`.
2. Run **Publish to GitHub** from the Command Palette (**Ctrl+Shift+P** on Windows). Sign in and choose the repository's visibility. Verify that `app.py`, `adapters.py`, `requirements.txt`, and `philippines_traffic_controls.sqlite3` are at the repo root. Include `assets/`, `models/`, and `.streamlit/`. Keep the exact casing of asset filenames. [VS Code source control guide](https://code.visualstudio.com/docs/sourcecontrol/quickstart)
3. Open [Streamlit Community Cloud](https://share.streamlit.io/), connect GitHub, and choose **Create app**. Select your repo and branch, enter `app.py` as the main file path, and select Python **3.12** in **Advanced settings**. Click **Deploy**. [Streamlit deployment guide](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)

## Tests

Run the model and adapter tests from the project root.

```powershell
python -m unittest models.test_traffic_model models.test_adapters
```

To check the live map services, run `python -m models.test_map` with an internet connection.

## Map data 

Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). Place search uses Photon/Komoot and routing uses FOSSGIS. The app uses the bundled SQLite database to look up candidate traffic lights and stop signs in the Philippines.
