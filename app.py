"""Compare two journeys in a three-step retro traffic simulator."""

from base64 import b64encode
from copy import deepcopy
from html import escape
from importlib import reload
from inspect import signature
from io import BytesIO
from pathlib import Path
import time

import numpy as np
from PIL import Image
import plotly.graph_objects as go
import streamlit as st

import adapters
from models import route_finder, traffic_model

ASSETS = Path(__file__).resolve().parent / "assets"
AUDIO_FILES = (
    "bgmusic.mp3", "button1.MP3", "button2.MP3", "car_moving.MP3",
    "error.MP3", "mainstartpage.MP3", "monkesound.MP3",
)


SAMPLE_ROUTES = [
    {"id": "a", "name": "Option A", "distance_km": 17.0, "speed_kph": 35.0,
     "lights": 8, "stops": 2, "source": "illustrative", "marker_status": "manual"},
    {"id": "b", "name": "Option B", "distance_km": 20.0, "speed_kph": 35.0,
     "lights": 5, "stops": 3, "source": "illustrative", "marker_status": "manual"},
]
ROUTE_FIELDS = (
    ("distance_km", "distance"), ("speed_kph", "speed"),
    ("lights", "lights"), ("stops", "stops"),
)
LIGHT_DELAYS = ((10, 25), (45, 50), (90, 25))
STOP_DELAYS = ((10, 25), (30, 50), (60, 25))
STEP_NAMES = ("Trips", "Simulation", "Results")


def empty_routes():
    return [
        {**sample, **{field: None for field, _ in ROUTE_FIELDS}, "source": "empty"}
        for sample in SAMPLE_ROUTES
    ]


def replace_route_pair(routes=None):
    ss.routes = empty_routes() if routes is None else deepcopy(routes)
    for slot, route in enumerate(ss.routes):
        for field, prefix in ROUTE_FIELDS:
            ss[f"{prefix}_{slot}"] = route[field]
    ss.results = None
    ss.sim_error = ""


def audio_cue(sound, event_id):
    return f'data-traffic-sound="{sound}" data-traffic-event="{event_id}"'


def next_audio_event():
    ss.audio_event += 1
    return ss.audio_event


def lookup_feedback(message, *, warning=False, event_id=None):
    cue = audio_cue("error", event_id if event_id is not None else next_audio_event())
    st.html(f'<span hidden {cue}></span>')
    (st.warning if warning else st.error)(message)


def audio_sources():
    st.html('<style>.st-key-traffic_audio_sources {display: none !important;}</style>')
    with st.container(key="traffic_audio_sources"):
        for filename in AUDIO_FILES:
            path = ASSETS / filename
            if path.is_file():
                with st.container(key=f"sound_{path.stem}"):
                    st.audio(path, format="audio/mpeg")


def check_route_modules():
    """Recover a stale import when the local file has already been updated."""
    project = ASSETS.parent
    for module, relative_path in (
        (route_finder, "models/route_finder.py"),
        (adapters, "adapters.py"),
    ):
        expected_path = (project / relative_path).resolve()
        imported_path = getattr(module, "__file__", None)
        if not imported_path or Path(imported_path).resolve() != expected_path:
            raise ValueError(
                f"Python loaded {module.__name__} from {imported_path}. "
                f"Start Streamlit from {project} so it can load {expected_path}."
            )
        if "via" not in signature(module.find_routes).parameters:
            reload(module)
            if "via" not in signature(module.find_routes).parameters:
                raise ValueError(f"Replace {expected_path} with the updated paired-route file.")


@st.cache_data(show_spinner=False)
def map_portrait():
    with Image.open(ASSETS / "monke.png") as portrait:
        portrait.thumbnail((88, 88), Image.Resampling.LANCZOS)
        output = BytesIO()
        portrait.save(output, format="PNG")
    return b64encode(output.getvalue()).decode("ascii")


def route_map(selected, routes):
    import folium
    from streamlit_folium import st_folium

    m = folium.Map(tiles="OpenStreetMap", control_scale=True)
    bounds = []
    for i, route in enumerate(routes):
        points = route["geometry"]
        bounds.extend(points)
        folium.PolyLine(points, color=("#2a7371", "#b94671")[i],
                        weight=(8, 4)[i], tooltip=f"Option {'AB'[i]}").add_to(m)
    portrait = map_portrait()
    for (label, color), place in zip((("Start", "#2a7371"), ("Destination", "#b94671")), selected):
        point = (place["lat"], place["lon"])
        bounds.append(point)
        marker_html = (
            f'<div aria-hidden="true" style="width:44px;height:44px;box-sizing:border-box;'
            f'border:3px solid {color};border-radius:50% 50% 50% 0;transform:rotate(-45deg);'
            'background:#fff9ed;box-shadow:0 2px 5px #17323880;overflow:hidden">'
            f'<img src="data:image/png;base64,{portrait}" alt="" '
            'style="width:100%;height:100%;object-fit:contain;transform:rotate(45deg)">'
            '</div>'
        )
        icon = folium.DivIcon(
            html=marker_html, icon_size=(44, 44), icon_anchor=(22, 49),
            class_name="portrait-map-pin",
        )
        folium.Marker(point, icon=icon, tooltip=label, title=label, alt=label).add_to(m)
    m.fit_bounds(bounds, padding=(18, 18))
    return st_folium(m, key=f"pair_map_{ss.map_generation}_{len(routes)}",
                     height=340, use_container_width=True,
                     returned_objects=["last_clicked"] if len(routes) == 1 else [])


@st.dialog("Look up a route", width="large")
def map_lookup():
    st.caption("Search for a starting place and destination, then select both places to find two driving routes.")
    c1, c2 = st.columns(2)
    origin_query = c1.text_input("Starting place", value="")
    destination_query = c2.text_input("Destination", value="")
    choices_area = st.container(key="map_place_choices")
    with st.container(key="map_lookup_actions"):
        search_column, find_column = st.columns(2)
    queries = (origin_query.strip(), destination_query.strip())
    if queries != ss.get("place_queries"):
        ss.place_queries = queries
        ss.origin_options, ss.destination_options, ss.api_routes = [], [], []
    if search_column.button("Search for places", width="stretch"):
        ss.search_number += 1
        ss.origin_options, ss.destination_options, ss.api_routes = [], [], []
        try:
            ss.origin_options, ss.destination_options = [adapters.search_locations(q) for q in queries]
            if not all((ss.origin_options, ss.destination_options)):
                lookup_feedback("No match for one or both places. Try a different place name.", warning=True)
        except (adapters.ServiceUnavailable, ValueError) as exc:
            lookup_feedback(str(exc))
    selected = []
    for label, options in (("starting place", ss.origin_options), ("destination", ss.destination_options)):
        if options:
            index = choices_area.selectbox(
                f"Select {label}", list(range(len(options))), index=None,
                format_func=lambda i, choices=options: choices[i]["label"],
                key=f"{label}_{ss.search_number}",
            )
            selected.append(options[index] if index is not None else None)
        else:
            selected.append(None)
    if selected != ss.get("map_endpoints"):
        ss.map_endpoints = selected
        ss.api_routes = []
    if find_column.button("Find routes", disabled=not all(selected), width="stretch"):
        ss.map_generation = ss.get("map_generation", 0) + 1
        ss.api_routes = []
        ss.last_waypoint = None
        ss.waypoint_error = ""
        try:
            check_route_modules()
            ss.api_routes = adapters.find_routes(*selected)
            if not ss.api_routes:
                lookup_feedback("No driving route was found. Try another pair of places.", warning=True)
        except (adapters.ServiceUnavailable, ValueError) as exc:
            lookup_feedback(str(exc))

    if ss.api_routes:
        legend = '<span class="map-option-a">Option A · teal</span>'
        if len(ss.api_routes) == 2:
            legend += '<span class="map-option-b">Option B · pink</span>'
        st.html(f'<div class="map-route-legend">{legend}</div>')
        if len(ss.api_routes) == 1:
            st.info("Click another road on the map for Option B to pass through. Both routes will use your selected start and destination.")
        interaction = route_map(selected, ss.api_routes)
        point = (interaction or {}).get("last_clicked")
        if len(ss.api_routes) == 1 and point and point != ss.last_waypoint:
            ss.last_waypoint = point
            ss.waypoint_error_event = next_audio_event()
            try:
                check_route_modules()
                candidates = adapters.find_routes(*selected, via=point)
                if not candidates:
                    ss.waypoint_error = "No driving route through that point. Click another road."
                elif adapters.different_paths(ss.api_routes[0]["geometry"], candidates[0]["geometry"]):
                    ss.api_routes = [ss.api_routes[0], candidates[0]]
                    st.rerun(scope="fragment")
                else:
                    ss.waypoint_error = "That point follows the same path. Click a different road for Option B."
            except (adapters.ServiceUnavailable, ValueError) as exc:
                ss.waypoint_error = str(exc)
        if len(ss.api_routes) == 1 and ss.waypoint_error:
            lookup_feedback(ss.waypoint_error, warning=True, event_id=ss.waypoint_error_event)
        for letter, route in zip("AB", ss.api_routes):
            lights, stops = (route[k] if route[k] is not None else "unknown" for k in ("lights", "stops"))
            st.html(f'<p class="map-route-summary"><strong>Option {letter}</strong> · '
                    f'{route["distance_km"]:.2f} km · Traffic lights: {lights} · Stop signs: {stops}</p>')
            if route["marker_error"]:
                st.caption(route["marker_error"])
        if len(ss.api_routes) == 2:
            with st.container(key="map_apply_routes"):
                if st.button("Use these two routes"):
                    ss.pending_map_pair = ss.api_routes
                    st.rerun()
    st.html(
        '<p class="map-credits">Map data © OpenStreetMap contributors; '
        'search by Photon/Komoot; routing by FOSSGIS.</p>'
    )


def apply_pending_map_pair():
    mapped_pair = ss.pop("pending_map_pair", None)
    if mapped_pair:
        pair = deepcopy(ss.routes)
        for card, mapped in zip(pair, mapped_pair):
            for field in ("distance_km", "lights", "stops", "marker_status", "source"):
                card[field] = mapped[field]
        replace_route_pair(pair)


def move_to(step):
    ss.direction = "back" if step < ss.step else "forward"
    ss.step = step
    st.rerun()


def heading(title):
    st.html(f'<header class="screen-heading"><h1>{escape(title)}</h1></header>')


def console_header():
    flag = b64encode((ASSETS / "flag.png").read_bytes()).decode("ascii")
    st.html(
        '<div class="console-header"><div class="console-brand">'
        f'<img src="data:image/png;base64,{flag}" alt="" '
        'style="width:28px;height:28px;object-fit:contain;">'
        'GO! GO! GO?</div></div>'
    )


def render_step_tracker():
    steps = []
    for number, name in enumerate(STEP_NAMES, 1):
        state = ""
        if number == ss.step:
            state = ' aria-current="step"'
        elif number < ss.step:
            state = ' class="done"'
        steps.append(f"<li{state}><b>{number:02}</b>{name}</li>")

    st.html(
        '<ol class="step-track" aria-label="Simulation progress">'
        + "".join(steps)
        + "</ol>"
    )

@st.cache_data(show_spinner=False)
def pit_sprite_data():
    path = ASSETS / "pit-sprite.png"
    return b64encode(path.read_bytes()).decode("ascii") if path.is_file() else ""


def render_pit_sprite():
    sprite = pit_sprite_data()
    if sprite:
        st.html('<div class="pit-sprite-space" aria-hidden="true">'
                f'<div class="pit-sprite" style="background-image:url(data:image/png;base64,{sprite})"></div>'
                '</div>')


def actions(left_label, right_label, screen):
    render_pit_sprite()
    with st.container(key=f"actions_{screen}"):
        left, right = st.columns(2)
        back = left.button(left_label, width="stretch")
        advance = right.button(right_label, type="primary", width="stretch")
    return back, advance


def route_source(route):
    if route["source"] == "route service":
        return ("Map distance and counts" if route["marker_status"] == "available"
                else "Map distance only")
    return {"empty": "Enter route details", "manually adjusted": "Edited by you",
            "illustrative": "Sample route"}[route["source"]]


def mark_manually_adjusted(slot):
    ss.routes[slot]["source"] = "manually adjusted"
    ss.results = None


def route_inputs(slot):
    route = ss.routes[slot]
    letter = "AB"[slot]
    initial_speed = route["speed_kph"]
    dial_angle = round(min(initial_speed or 0, 120) * 1.5)
    speed_text = "–" if initial_speed is None else f"{initial_speed:g}"
    for field, prefix in ROUTE_FIELDS:
        ss.setdefault(f"{prefix}_{slot}", route[field])
    with st.container(key=f"route_{route['id']}"):
        st.html(
            f'<div class="route-heading"><h2 class="route-label"><b aria-hidden="true">{letter}</b>'
            f'Option {letter}</h2>'
            f'<div class="speedometer" data-speedometer="speed_{slot}" aria-hidden="true" '
            f'title="Speedometer, 0–120 km/h">'
            f'<i class="speedometer-dial" style="--speed-angle: {dial_angle}deg"></i>'
            f'<div class="speedometer-reading"><strong>{speed_text}</strong><small>km/h</small></div>'
            '</div></div>'
        )
        distance, speed = st.columns(2)
        route["distance_km"] = distance.number_input(
            "Distance (km)", min_value=0.000001, format="%.3f", value=None, step=0.1,
            key=f"distance_{slot}", on_change=mark_manually_adjusted, args=(slot,),
        )
        route["speed_kph"] = speed.number_input(
            "Speed (km/h)", min_value=1.0, value=None, step=1.0,
            key=f"speed_{slot}", on_change=mark_manually_adjusted, args=(slot,),
            help="Assumed speed while moving. Waiting at lights and stops is added separately.",
        )
        lights, stops = st.columns(2)
        route["lights"] = lights.number_input(
            "Traffic lights", min_value=0, value=None, step=1,
            key=f"lights_{slot}", on_change=mark_manually_adjusted, args=(slot,),
        )
        route["stops"] = stops.number_input(
            "Stop signs", min_value=0, value=None, step=1,
            key=f"stops_{slot}", on_change=mark_manually_adjusted, args=(slot,),
        )
        note = route_source(route)
        needs_counts = note == "Map distance only"
        if needs_counts:
            note = "Map distance only · Enter or check both counts."
        elif note == "Map distance and counts":
            note += " · Verify counts before running."
        st.html(f'<div class="route-note{" attention" if needs_counts else ""}">{note}</div>')


def road_scene():
    cue = audio_cue("car_moving", ss.scene_audio_event)
    st.html(
        f'<section class="drive-scene running-scene" role="status" {cue}>'
        '<h1>Simulating trips…</h1>'
        '<div class="pit-building" aria-hidden="true"><i></i><i></i><i></i></div>'
        '<div class="road" aria-hidden="true">'
        '<div class="finish-line"></div>'
        '<div class="car"><i></i>'
        f'<img class="car-rider" src="data:image/png;base64,{portrait_data()}" alt="">'
        '<i></i></div></div></section>'
    )


def portrait_data():
    return b64encode((ASSETS / "monke.png").read_bytes()).decode("ascii")


def begin_intro():
    ss.intro_phase = "loading"


def finish_intro():
    if ss.intro_phase == "loading":
        ss.intro_phase = "complete"


def intro_screen():
    with st.container(key="power_on"):
        st.button("Power on", type="primary", width="stretch", on_click=begin_intro)


def intro_loading_screen():
    cue = audio_cue("monkesound", ss.scene_audio_event)
    st.html(
        f'<section class="intro-loading" role="status" {cue}>'
        '<p>Starting…</p>'
        f'<img class="intro-portrait" src="data:image/png;base64,{portrait_data()}" alt="">'
        '</section>'
    )


def welcome_screen():
    image = portrait_data()
    cue = audio_cue("mainstartpage", ss.scene_audio_event)
    st.html(f"""
        <style>
            @keyframes home-shake {{
                0%, 40%, 100% {{ transform: translateX(0) rotate(0); }}
                10% {{ transform: translateX(-5px) rotate(-3deg); }}
                20% {{ transform: translateX(5px) rotate(3deg); }}
                30% {{ transform: translateX(-3px) rotate(-2deg); }}
            }}
        </style>

        <header {cue} style="text-align:center; margin:0 0 6px;">
    <h1 style="margin:0; padding:0; color:#173238;
               font-size:clamp(2rem, 6vw, 3.75rem);
               font-weight:850; line-height:1; letter-spacing:-0.045em;
               text-shadow:2px 2px 0 #ffb6b9;">
        GO! GO! GO?
    </h1>
    <p style="margin:8px 0 0; color:#405c5e;
              font-size:clamp(0.72rem, 2vw, 0.9rem);
              font-weight:700; letter-spacing:0.14em;
              text-transform:uppercase;">
        A Traffic Simulator
    </p>
    <p class="home-description">Compare two routes and see how intersection waits affect travel time.</p>
</header>

        <img src="data:image/png;base64,{image}" alt="Rufa Mae"
             style="display:block; width:min(100%, 300px); max-height:42dvh;
                    object-fit:contain; margin:0 auto; transform-origin:50% 85%;
                    animation:home-shake 2.4s ease-in-out infinite;">
    """)

    with st.container(key="home_start"):
        if st.button("Start >", type="primary", width="stretch"):
            move_to(1)

def trip_screen():
    heading("Plan your trips")
    with st.container(key="actions_route_pair"):
        sample, clear = st.columns(2)
        sample.button("Load sample routes", width="stretch", on_click=replace_route_pair,
                      args=(SAMPLE_ROUTES,))
        clear.button("Clear inputs", width="stretch", on_click=replace_route_pair)
    with st.container(key="trip_grid"):
        for slot, column in enumerate(st.columns(2)):
            with column:
                route_inputs(slot)
    render_pit_sprite()
    with st.container(key="actions_trips"):
        home, map_column, next_column = st.columns([1, 1.35, 1.5])
        start = home.button("Home", width="stretch")
        lookup = map_column.button("Find route", width="stretch", help="Optional map lookup")
        complete = all(route[field] is not None for route in ss.routes for field, _ in ROUTE_FIELDS)
        advance = next_column.button("Continue", type="primary", width="stretch", disabled=not complete)
    if start:
        move_to(0)
    if lookup:
        map_lookup()
    if advance:
        move_to(2)


def data_table(headers, rows, first_column_heading=False):
    """Build compact semantic tables with plain-text cell contents."""
    head = "".join(f'<th scope="col">{escape(str(value))}</th>' for value in headers)
    body = []
    for row in rows:
        cells = [f"<td>{escape(str(value))}</td>" for value in row]
        if first_column_heading:
            cells[0] = f'<th scope="row">{escape(str(row[0]))}</th>'
        body.append("<tr>" + "".join(cells) + "</tr>")
    return f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table>"


def settings_screen():
    heading("Set up the simulation")
    with st.container(key="wait_tables"):
        columns = st.columns(2)
        for column, name, delays in zip(columns, ("Traffic lights", "Stop signs"),
                                        (LIGHT_DELAYS, STOP_DELAYS)):
            table = data_table(("Wait (sec)", "Chance"), [(delay, f"{chance}%") for delay, chance in delays])
            with column:
                st.html(f'<section class="wait-card"><h2>{name}</h2>{table}</section>')
    with st.container(key="sim_inputs"):
        trips_col, seed_col = st.columns(2)
        ss.sim_trips = trips_col.number_input(
            "Simulated trips per route", min_value=100, max_value=10000,
            value=ss.sim_trips, step=100, key="run_count",
            help="More simulated trips produce a steadier average.",
        )
        with seed_col.popover("Advanced settings", width="stretch"):
            ss.sim_seed = st.number_input(
                "Random seed", min_value=0, value=ss.sim_seed, step=1, key="run_seed",
                help="Use the same seed and inputs to reproduce the results.",
            )
    if ss.sim_error:
        lookup_feedback(ss.sim_error, event_id=ss.sim_error_event)
    back, run = actions("< Trip inputs", "Run simulation >", "settings")
    if back:
        ss.sim_error = ""
        move_to(1)
    if run:
        ss.sim_error = ""
        ss.running = True
        ss.direction = "forward"
        st.rerun()


def run_model():
    lights = traffic_model.DelayTable(LIGHT_DELAYS)
    stops = traffic_model.DelayTable(STOP_DELAYS)
    routes = deepcopy(ss.routes)
    settings = {"mode": "stochastic", "trips": int(ss.sim_trips), "seed": int(ss.sim_seed),
                "light_table": list(lights.outcomes), "stop_table": list(stops.outcomes),
                "fixed_light_s": lights.mean_seconds, "fixed_stop_s": stops.mean_seconds}
    samples = adapters.run_simulation(routes, settings)
    baseline = adapters.run_simulation(routes, {**settings, "mode": "basic"})
    sensitivity = []
    for multiplier in (0.8, 1.0, 1.2):
        changed = deepcopy(routes[0])
        changed["speed_kph"] *= multiplier
        values = adapters.run_simulation([changed], settings)[changed["id"]]
        sensitivity.append({"Option A speed (km/h)": round(changed["speed_kph"], 1),
                            "Average trip time (min)": round(float(values.mean()), 2)})
    return {"routes": routes, "settings": settings, "samples": samples,
            "baseline": baseline, "sensitivity": sensitivity}


def running_screen():
    road_scene()
    start = time.monotonic()
    try:
        ss.results = run_model()
    except (ValueError, KeyError) as exc:
        ss.results = None
        ss.sim_error = f"Please check your inputs: {exc}"
        ss.sim_error_event = next_audio_event()
    finally:
        ss.running = False
    if ss.results is not None:
        # Give a fast simulation enough time to show one drive across the screen.
        time.sleep(max(0, 2.4 - (time.monotonic() - start)))
        move_to(3)
    st.rerun()


def results_screen():
    result = ss.results
    routes = result["routes"]
    heading("Your trip results")
    averages = [float(result["samples"][route["id"]].mean()) for route in routes]
    difference = abs(averages[0] - averages[1])
    faster = routes[averages.index(min(averages))]["name"]
    verdict = ("Both options have nearly the same average." if difference < 0.01
               else f"{faster} averaged {difference:.2f} min faster.")
    stats = [
        f'<div class="result-stat"><span>{escape(route["name"])} avg.</span>'
        f'<strong>{average:.2f} <small>min</small></strong></div>'
        for route, average in zip(routes, averages)
    ]

    with st.container(key="results_body"):
        st.html('<div class="result-strip">' + "".join(stats) +
                f'<div class="result-verdict">{escape(verdict)}</div></div>')
        spread, breakdown, speed_test = st.tabs(("Time spread", "Trip breakdown", "Speed changes"))
        with spread:
            render_spread(result)
        with breakdown:
            render_breakdown(result)
        with speed_test:
            render_speed_test(result)

    render_pit_sprite()
    actions_container = st.container(key="actions_results")
    with actions_container:
        left, right = st.columns(2)
        edit = left.button("< Edit trips", width="stretch")
        settings = right.button("Settings", width="stretch")
    if edit:
        move_to(1)
    if settings:
        move_to(2)


def render_spread(result):
    chart = go.Figure()
    rows = []
    for route, color in zip(result["routes"], ("#2a7371", "#a34b66")):
        sample = result["samples"][route["id"]]
        q1, median, q3 = np.percentile(sample, (25, 50, 75))
        whisker_limit = 1.5 * (q3 - q1)
        inside = sample[(sample >= q1 - whisker_limit) & (sample <= q3 + whisker_limit)]
        # A whisker cannot end inside the box when a quartile is interpolated.
        lower, upper = min(q1, inside.min()), max(q3, inside.max())
        name = route["name"]
        chart.add_trace(go.Box(
            y=[name], q1=[q1], median=[median], q3=[q3],
            lowerfence=[lower], upperfence=[upper], name=name,
            boxpoints=False, marker_color=color, orientation="h",
        ))
        rows.append((name, *(f"{value:.2f}" for value in (lower, q1, median, q3, upper))))
    chart.update_layout(
        height=134, showlegend=False, paper_bgcolor="#fffcf5", plot_bgcolor="#fffcf5",
        margin=dict(l=8, r=14, t=8, b=41), hovermode=False,
        font=dict(family="system-ui, Segoe UI, sans-serif", size=13, color="#173238"),
        xaxis=dict(title="Trip time (minutes)", gridcolor="#dee8dd", tickangle=0,
                   fixedrange=True, zeroline=False, automargin=True),
        yaxis=dict(autorange="reversed", fixedrange=True, automargin=True),
    )
    with st.container(key="spread_content"):
        st.plotly_chart(chart, width="stretch", theme=None, config={"staticPlot": True})
        table = data_table(("Route", "Lower", "25%", "Median", "75%", "Upper"),
                           rows, first_column_heading=True)
        st.html(f'<div class="result-table spread-table">{table}</div>')
    comparison_notes(result["routes"])


def comparison_notes(routes):
    notes = []
    if routes[0]["source"] != routes[1]["source"]:
        notes.append("The options use different input sources. Check both sets of inputs before comparing routes.")
    if routes[0]["speed_kph"] != routes[1]["speed_kph"]:
        notes.append("The assumed speeds differ. Use the same speed to isolate distance and wait differences.")
    if any(route["lights"] + route["stops"] == 0 for route in routes):
        notes.append("An option with zero entered traffic controls has no random waits in this model.")
    if notes:
        with st.container(key="chart_notes"), st.popover(f"Notes ({len(notes)})"):
            for note in notes:
                st.write(note)


def render_breakdown(result):
    measures = ("Input source", "Distance (km)", "Speed (km/h)", "Traffic lights", "Stop signs",
                "Driving (min)", "Avg. waits (min)", "With avg. waits (min)",
                "Simulated avg. (min)", "Median (min)", "90th percentile (min)")
    columns = []
    for route in result["routes"]:
        route_id = route["id"]
        sample = result["samples"][route_id]
        driving = 60 * route["distance_km"] / route["speed_kph"]
        baseline = float(result["baseline"][route_id][0])
        columns.append((
            route_source(route), f'{route["distance_km"]:.2f}', f'{route["speed_kph"]:.2f}',
            route["lights"], route["stops"], f"{driving:.2f}", f"{baseline - driving:.2f}",
            f"{baseline:.2f}", f"{sample.mean():.2f}", f"{np.median(sample):.2f}",
            f"{np.quantile(sample, .9):.2f}",
        ))
    rows = list(zip(measures, *columns))
    headers = ("Measure", "Option A", "Option B")
    tables = [
        f'<div class="result-table">{data_table(headers, group, first_column_heading=True)}</div>'
        for group in (rows[:5], rows[5:])
    ]
    short_sources = {"Sample route": "Sample", "Edited by you": "Edited",
                     "Map distance and counts": "Map + counts", "Map distance only": "Map distance"}
    source_label, source_a, source_b = rows[0]
    mobile_rows = [
        (source_label, short_sources.get(source_a, source_a), short_sources.get(source_b, source_b)),
        *[(label.removesuffix(" (min)"), value_a, value_b) for label, value_a, value_b in rows[1:]],
    ]
    mobile_table = data_table(("Measure", "A", "B"), mobile_rows, first_column_heading=True)
    st.html(f'<div class="breakdown-tables">{"".join(tables)}</div>'
            f'<div class="result-table breakdown-mobile">{mobile_table}</div>')
    st.html('<div class="model-note">Times are in minutes. About 9 in 10 trips finish within the 90th percentile time.</div>')


def render_speed_test(result):
    scenarios = ("20% slower", "Entered speed", "20% faster")
    rows = [(scenario, f'{item["Option A speed (km/h)"]:.1f}',
             f'{item["Average trip time (min)"]:.2f}')
            for scenario, item in zip(scenarios, result["sensitivity"])]
    table = data_table(("Option A", "Speed (km/h)", "Average (min)"), rows, first_column_heading=True)
    st.html(f'<div class="result-table">{table}</div>')
    st.html('<div class="model-note">Only Option A’s speed changes. '
            'Distance, control counts, and wait chances stay the same.</div>')


def render_utility_controls():
    st.html("""
        <div class="utility-controls">
          <button type="button" class="help-toggle" data-guide-open
                  aria-label="How to play" aria-haspopup="dialog" aria-controls="traffic-guide">?</button>
          <button type="button" class="music-toggle" data-music-toggle
                  aria-label="Mute background music" aria-pressed="false">Music on</button>
        </div>
        <dialog id="traffic-guide" class="traffic-guide" aria-labelledby="traffic-guide-title">
          <header class="guide-header">
            <h2 id="traffic-guide-title">How to play</h2>
            <button type="button" class="guide-close" data-guide-close aria-label="Close guide">×</button>
          </header>
                    <div class="guide-content">
            <p>Press <strong>Power on</strong>, then <strong>Start</strong>.</p>
            <ol class="guide-steps">
              <li>
                <h3>Plan your trips</h3>
                <p><strong>Quick start.</strong> Choose <strong>Load sample routes</strong> to fill both options.</p>
                <p><strong>Enter your own.</strong> Add distance, driving speed, lights, and stop signs for each route. Enter 0 when there are none.</p>
                <p><strong>Use the map.</strong> Open <strong>Find route</strong>, select your start and destination, then choose <strong>Find routes</strong>. If only Option A appears, click another road for Option B. Apply both routes and fill in your speeds and any missing counts.</p>
              </li>
              <li>
                <h3>Run the simulation</h3>
                <p><strong>Wait tables.</strong> Check the example delays and how often each one is used.</p>
                <p><strong>Trip count.</strong> More trips generally give steadier averages. Set a count and select <strong>Run simulation</strong>.</p>
                <p><strong>Random seed.</strong> Use the same seed and inputs to repeat your results.</p>
              </li>
              <li>
                <h3>Read your results</h3>
                <p>The lower average is faster under your settings. Times are estimates in minutes.</p>
                <p><strong>Time spread.</strong> The box shows the middle half of trips. A wider box means more variation.</p>
                <p><strong>Trip breakdown.</strong> See how much time comes from driving and waiting.</p>
                <p><strong>Speed changes.</strong> See how changing Option A’s speed affects its travel time.</p>
              </li>
            </ol>
          </div>
        </dialog>
    """)


st.set_page_config(
    page_title="Go! Go! Go?",
    page_icon=str(ASSETS / "flag.png"),
    layout="wide",
    initial_sidebar_state="collapsed",
)
st.html(ASSETS / "styles.css")
st.html(ASSETS / "intro.css")
# Load trusted UI code through Streamlit's component renderer.
traffic_ui = st.components.v2.component(
    "traffic_ui", js=(ASSETS / "app.js").read_text(encoding="utf-8")
)
ss = st.session_state
for key, default in {
    "routes": empty_routes(), "origin_options": [], "destination_options": [],
    "search_number": 0, "api_routes": [], "results": None, "step": 0,
    "direction": "forward", "sim_trips": 10000, "sim_seed": 42,
    "sim_error": "", "running": False, "intro_phase": "ready",
    "audio_event": 0, "audio_scene": None, "scene_audio_event": 0,
    "sim_error_event": None, "waypoint_error_event": None,
}.items():
    if key not in ss:
        ss[key] = deepcopy(default)
if len(ss.routes) != 2 or [route.get("id") for route in ss.routes] != ["a", "b"]:
    replace_route_pair()
    ss.results = None
for i, route in enumerate(ss.routes):
    route["name"] = f"Option {'AB'[i]}"
if ss.step == 3 and ss.results is None:
    ss.step = 1
apply_pending_map_pair()

scene, render = (("running", running_screen) if ss.running else {
    0: ("welcome", welcome_screen), 1: ("trips", trip_screen), 2: ("settings", settings_screen), 3: ("results", results_screen),
}[ss.step])
if ss.step == 0 and ss.intro_phase == "ready":
    scene, render = "intro", intro_screen
elif ss.step == 0 and ss.intro_phase == "loading":
    scene, render = "boot", intro_loading_screen
if ss.audio_scene != scene:
    ss.audio_scene = scene
    ss.scene_audio_event = next_audio_event()

audio_sources()
with st.container(key="console"):
    console_header()
    with st.container(key=f"screen_{scene}_{ss.direction}"):
        if ss.step > 0:
            render_step_tracker()
        render()
    st.html('<div class="console-footer"><i class="power-light" aria-hidden="true"></i></div>')
render_utility_controls()
traffic_ui(
    key="traffic_ui",
    data={"scene": scene, "direction": ss.direction},
    on_intro_finished_change=finish_intro,
)
