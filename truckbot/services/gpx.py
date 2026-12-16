from html import escape


def build_gpx(coordinates: list[list[float]], name: str = "Маршрут") -> str:
    """Generate GPX 1.1 from ORS coordinates [[lon, lat, ?ele], ...]."""
    safe_name = escape(name)
    points = "\n".join(
        f'      <trkpt lat="{coord[1]}" lon="{coord[0]}"></trkpt>'
        for coord in coordinates
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<gpx version="1.1" creator="TruckMapBot"'
        ' xmlns="http://www.topografix.com/GPX/1/1">\n'
        f"  <trk>\n    <name>{safe_name}</name>\n    <trkseg>\n"
        f"{points}\n    </trkseg>\n  </trk>\n</gpx>"
    )
