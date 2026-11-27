"""Look up mapped controls in the local Philippines OSM snapshot.

OpenStreetMap contributors, ODbL: https://www.openstreetmap.org/copyright
Snapshot source: https://download.geofabrik.de/asia/philippines.html
Data may be incomplete or older/different from routing data. Treat markers as
candidates to review; node presence does not confirm direction or intersection.
"""
from pathlib import Path
import sqlite3
from .traffic_controls import TrafficControl, TrafficControlResults, TrafficControlError

DATABASE = Path(__file__).resolve().parents[1] / "philippines_traffic_controls.sqlite3"

def find_traffic_controls(route):
    """Look up exact IDs in a route returned by route_finder.find_routes()."""
    try:
        raw_ids = tuple(route.osm_node_ids)
    except (AttributeError, TypeError) as exc:
        raise ValueError('A route with map node IDs is required.') from exc
    if not raw_ids:
        raise TrafficControlError('This route has no map-node IDs; counts are unavailable.')
    if any(isinstance(x,bool) or not isinstance(x,int) or x<=0 for x in raw_ids):
        raise ValueError('Route node IDs must be positive whole numbers.')
    geometry = getattr(route, 'geometry', ())
    if geometry and any(not (116 <= lon <= 127 and 4 <= lat <= 22) for lon, lat in geometry):
        raise TrafficControlError('The local map snapshot covers the Philippines only; counts are unavailable for this route.')
    node_ids = tuple(dict.fromkeys(raw_ids))
    if not DATABASE.is_file():
        raise TrafficControlError('The local Philippines traffic-control database is missing. Place it in the project folder.')
    try:
        uri = DATABASE.resolve().as_uri() + '?mode=ro'
        with sqlite3.connect(uri, uri=True) as db:
            records = {}
            for start in range(0,len(node_ids),900):
                batch=node_ids[start:start+900]
                marks=','.join('?' for _ in batch)
                for row in db.execute('SELECT id,kind,lat,lon,direction,stop_type FROM controls WHERE id IN ('+marks+')',batch):
                    records[row[0]]=TrafficControl(*row)
    except sqlite3.Error as exc:
        raise TrafficControlError('Could not read the local map database. Make sure it is the correct file.') from exc
    return TrafficControlResults(tuple(records[i] for i in node_ids if i in records),len(node_ids))
