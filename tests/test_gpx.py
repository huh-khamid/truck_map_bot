"""Unit tests for GPX generation."""
import xml.etree.ElementTree as ET

import pytest
from truckbot.services.gpx import build_gpx


def _parse(gpx_str: str) -> ET.Element:
    return ET.fromstring(gpx_str)


def test_basic_output_is_valid_xml():
    coords = [[37.6, 55.75], [38.0, 56.0]]
    gpx = build_gpx(coords, name="Test")
    root = _parse(gpx)
    assert root.tag.endswith("gpx")


def test_track_name_present():
    gpx = build_gpx([[0.0, 0.0]], name="Маршрут А→Б")
    assert "Маршрут А→Б" in gpx


def test_coordinates_in_output():
    coords = [[37.617, 55.755], [38.0, 56.0]]
    gpx = build_gpx(coords)
    assert '55.755' in gpx
    assert '37.617' in gpx


def test_elevation_coordinate_handled():
    coords = [[37.617, 55.755, 150.0]]
    gpx = build_gpx(coords)
    assert "55.755" in gpx


def test_html_special_chars_escaped():
    gpx = build_gpx([[0.0, 0.0]], name="A <> B & C")
    root = _parse(gpx)
    # Must be valid XML (< and & not escaped would cause parse failure)
    assert root is not None


def test_empty_coordinates():
    gpx = build_gpx([])
    root = _parse(gpx)
    ns = {"gpx": "http://www.topografix.com/GPX/1/1"}
    pts = root.findall(".//gpx:trkpt", ns)
    assert pts == []
