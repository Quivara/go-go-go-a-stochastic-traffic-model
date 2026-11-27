from models.route_finder import Location, find_routes, search_locations, RouteFinderError
from models.traffic_controls import TrafficControlError
from models.traffic_controls_offline import find_traffic_controls

def main():
    try:
        # Search for our example locations.
        print("Searching for locations...\n")

        origins = search_locations("SM City Bacoor Philippines")
        destinations = search_locations("DLSU-D Gate 1 Dasmarinas Philippines")

        print("STARTING POINT RESULTS:")
        for index, place in enumerate(origins, start=1):
            print(f"{index}. {place.label}")

        print("\nDESTINATION RESULTS:")
        for index, place in enumerate(destinations, start=1):
            print(f"{index}. {place.label}")

        if not origins or not destinations:
            print("\nA location could not be found. Try the search again.")
        else:
            print(
                "\nFor this test, we'll use the first result for each location. "
                "Please check that the names above look correct."
            )

            origin = origins[0]
            destination = destinations[0]

            print("\nFinding routes...")
            routes = find_routes(origin, destination)

            if not routes:
                print("No routes were returned.")
            else:
                print(f"\nRoutes found: {len(routes)}")

                for index, route in enumerate(routes, start=1):
                    print(f"\nROUTE {index}")
                    print(f"Distance: {route.distance_km:.2f} km")
                    print("Some roads:", ", ".join(route.road_names[:5]) or "Not listed")

                    print("Checking mapped traffic controls...")

                    try:
                        controls = find_traffic_controls(route)

                        print(
                            "Traffic-light markers found:",
                            controls.traffic_light_count,
                        )
                        print(
                            "Stop-control markers found:",
                            controls.stop_count,
                        )
                        print(
                            "Note: These are map markers to review, "
                            "not verified intersection counts."
                        )

                    except TrafficControlError as error:
                        print("Could not check traffic controls:", error)

    except (RouteFinderError, ValueError) as error:
        print("\nThe test could not be completed:", error)


if __name__ == "__main__":
    main()
