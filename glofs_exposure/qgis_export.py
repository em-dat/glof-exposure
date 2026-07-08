"""Write minimal QGIS 3 project files (.qgs) without requiring a QGIS installation."""

from __future__ import annotations

import uuid
import warnings
from pathlib import Path
from xml.etree import ElementTree as ET

import geopandas as gpd


def write_fgb(gdf: gpd.GeoDataFrame, path: Path) -> None:
    """Write as FlatGeobuf (.fgb) tagged OGC:CRS84 (lon/lat WGS84).

    OGC:CRS84 declares longitude ORDER[1], matching how QGIS reads .fgb files
    when added directly. Skips with a warning if the file is locked by QGIS.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        gdf.to_crs("OGC:CRS84").to_file(str(path), driver="FlatGeobuf")
    except PermissionError:
        warnings.warn(f"{path.name} is locked by another process (QGIS open?) — skipping")

# OGC:CRS84 — lon/lat axis order; used for individual data layers (FlatGeobuf)
_OGC_CRS84_WKT = (
    'GEOGCRS["WGS 84 (CRS84)",ENSEMBLE["World Geodetic System 1984 ensemble",'
    'MEMBER["World Geodetic System 1984 (Transit)"],'
    'MEMBER["World Geodetic System 1984 (G730)"],'
    'MEMBER["World Geodetic System 1984 (G873)"],'
    'MEMBER["World Geodetic System 1984 (G1150)"],'
    'MEMBER["World Geodetic System 1984 (G1674)"],'
    'MEMBER["World Geodetic System 1984 (G1762)"],'
    'MEMBER["World Geodetic System 1984 (G2139)"],'
    'ELLIPSOID["WGS 84",6378137,298.257223563,LENGTHUNIT["metre",1]],'
    'ENSEMBLEACCURACY[2.0]],PRIMEM["Greenwich",0,'
    'ANGLEUNIT["degree",0.0174532925199433]],'
    'CS[ellipsoidal,2],AXIS["geodetic longitude (Lon)",east,ORDER[1],'
    'ANGLEUNIT["degree",0.0174532925199433]],'
    'AXIS["geodetic latitude (Lat)",north,ORDER[2],'
    'ANGLEUNIT["degree",0.0174532925199433]],'
    'USAGE[SCOPE["Not known."],AREA["World."],BBOX[-90,-180,90,180]],'
    'ID["OGC","CRS84"]]'
)

# EPSG:4326 — lat/lon axis order; used for project CRS and map canvas
_EPSG4326_WKT = (
    'GEOGCRS["WGS 84",ENSEMBLE["World Geodetic System 1984 ensemble",'
    'MEMBER["World Geodetic System 1984 (Transit)"],'
    'MEMBER["World Geodetic System 1984 (G730)"],'
    'MEMBER["World Geodetic System 1984 (G873)"],'
    'MEMBER["World Geodetic System 1984 (G1150)"],'
    'MEMBER["World Geodetic System 1984 (G1674)"],'
    'MEMBER["World Geodetic System 1984 (G1762)"],'
    'MEMBER["World Geodetic System 1984 (G2139)"],'
    'ELLIPSOID["WGS 84",6378137,298.257223563,LENGTHUNIT["metre",1]],'
    'ENSEMBLEACCURACY[2.0]],PRIMEM["Greenwich",0,'
    'ANGLEUNIT["degree",0.0174532925199433]],'
    'CS[ellipsoidal,2],AXIS["geodetic latitude (Lat)",north,ORDER[1],'
    'ANGLEUNIT["degree",0.0174532925199433]],'
    'AXIS["geodetic longitude (Lon)",east,ORDER[2],'
    'ANGLEUNIT["degree",0.0174532925199433]],'
    'USAGE[SCOPE["Horizontal component of 3D system."],AREA["World."],BBOX[-90,-180,90,180]],'
    'ID["EPSG",4326]]'
)

# EPSG:3857 — Web Mercator; used by OpenTopoMap XYZ tile layer
_EPSG3857_WKT = (
    'PROJCRS["WGS 84 / Pseudo-Mercator",'
    'BASEGEOGCRS["WGS 84",ENSEMBLE["World Geodetic System 1984 ensemble",'
    'MEMBER["World Geodetic System 1984 (Transit)"],'
    'MEMBER["World Geodetic System 1984 (G730)"],'
    'MEMBER["World Geodetic System 1984 (G873)"],'
    'MEMBER["World Geodetic System 1984 (G1150)"],'
    'MEMBER["World Geodetic System 1984 (G1674)"],'
    'MEMBER["World Geodetic System 1984 (G1762)"],'
    'MEMBER["World Geodetic System 1984 (G2139)"],'
    'ELLIPSOID["WGS 84",6378137,298.257223563,LENGTHUNIT["metre",1]],'
    'ENSEMBLEACCURACY[2.0]],PRIMEM["Greenwich",0,'
    'ANGLEUNIT["degree",0.0174532925199433]],ID["EPSG",4326]],'
    'CONVERSION["Popular Visualisation Pseudo-Mercator",'
    'METHOD["Popular Visualisation Pseudo Mercator",ID["EPSG",1024]],'
    'PARAMETER["Latitude of natural origin",0,ANGLEUNIT["degree",0.0174532925199433],ID["EPSG",8801]],'
    'PARAMETER["Longitude of natural origin",0,ANGLEUNIT["degree",0.0174532925199433],ID["EPSG",8802]],'
    'PARAMETER["False easting",0,LENGTHUNIT["metre",1],ID["EPSG",8806]],'
    'PARAMETER["False northing",0,LENGTHUNIT["metre",1],ID["EPSG",8807]]],'
    'CS[Cartesian,2],AXIS["easting (X)",east,ORDER[1],LENGTHUNIT["metre",1]],'
    'AXIS["northing (Y)",north,ORDER[2],LENGTHUNIT["metre",1]],'
    'USAGE[SCOPE["Web mapping and visualisation."],'
    'AREA["World between 85.06°S and 85.06°N."],BBOX[-85.06,-180,85.06,180]],'
    'ID["EPSG",3857]]'
)


def _srs_element() -> ET.Element:
    """OGC:CRS84 — for individual data layers."""
    srs = ET.Element("spatialrefsys")
    ET.SubElement(srs, "wkt").text = _OGC_CRS84_WKT
    ET.SubElement(srs, "proj4").text = "+proj=longlat +datum=WGS84 +no_defs"
    ET.SubElement(srs, "srsid").text = "63159"
    ET.SubElement(srs, "srid").text = "520003159"
    ET.SubElement(srs, "authid").text = "OGC:CRS84"
    ET.SubElement(srs, "description").text = "WGS 84 (CRS84)"
    ET.SubElement(srs, "projectionacronym").text = "longlat"
    ET.SubElement(srs, "ellipsoidacronym").text = "EPSG:7030"
    ET.SubElement(srs, "geographicflag").text = "true"
    return srs


def _epsg4326_srs_element() -> ET.Element:
    """EPSG:4326 — for project CRS and map canvas destinationsrs."""
    srs = ET.Element("spatialrefsys", nativeFormat="Wkt")
    ET.SubElement(srs, "wkt").text = _EPSG4326_WKT
    ET.SubElement(srs, "proj4").text = "+proj=longlat +datum=WGS84 +no_defs"
    ET.SubElement(srs, "srsid").text = "3452"
    ET.SubElement(srs, "srid").text = "4326"
    ET.SubElement(srs, "authid").text = "EPSG:4326"
    ET.SubElement(srs, "description").text = "WGS 84"
    ET.SubElement(srs, "projectionacronym").text = "longlat"
    ET.SubElement(srs, "ellipsoidacronym").text = "EPSG:7030"
    ET.SubElement(srs, "geographicflag").text = "true"
    return srs


def _epsg3857_srs_element() -> ET.Element:
    """EPSG:3857 — for OpenTopoMap WMS layer."""
    srs = ET.Element("spatialrefsys", nativeFormat="Wkt")
    ET.SubElement(srs, "wkt").text = _EPSG3857_WKT
    ET.SubElement(srs, "proj4").text = (
        "+proj=merc +a=6378137 +b=6378137 +lat_ts=0 +lon_0=0 "
        "+x_0=0 +y_0=0 +k=1 +units=m +nadgrids=@null +wktext +no_defs"
    )
    ET.SubElement(srs, "srsid").text = "3857"
    ET.SubElement(srs, "srid").text = "3857"
    ET.SubElement(srs, "authid").text = "EPSG:3857"
    ET.SubElement(srs, "description").text = "WGS 84 / Pseudo-Mercator"
    ET.SubElement(srs, "projectionacronym").text = "merc"
    ET.SubElement(srs, "ellipsoidacronym").text = "EPSG:7030"
    ET.SubElement(srs, "geographicflag").text = "false"
    return srs


def _project_crs_element() -> ET.Element:
    """<projectCrs> — EPSG:4326 so QGIS Project Properties shows WGS 84."""
    proj_crs = ET.Element("projectCrs")
    proj_crs.append(_epsg4326_srs_element())
    return proj_crs


def _layer_id(name: str) -> str:
    return f"{name}_{uuid.uuid4().hex}"


def _vector_layer(name: str, datasource: str, geom_type: int, layer_id: str) -> ET.Element:
    """geom_type: 0=Point, 1=Line, 2=Polygon."""
    ml = ET.Element(
        "maplayer",
        type="vector",
        autoRefreshEnabled="0",
        autoRefreshTime="0",
        hasScaleBasedVisibilityFlag="0",
        readOnly="0",
    )
    ET.SubElement(ml, "id").text = layer_id
    ET.SubElement(ml, "datasource").text = datasource
    ET.SubElement(ml, "layername").text = name
    ET.SubElement(ml, "keywordList").append(ET.Element("value"))
    srs_wrap = ET.SubElement(ml, "srs")
    srs_wrap.append(_srs_element())
    ET.SubElement(ml, "provider", encoding="UTF-8").text = "ogr"
    ET.SubElement(ml, "vectorjoins")
    ET.SubElement(ml, "layerGeometryType").text = str(geom_type)
    return ml


def _raster_layer(name: str, datasource: str, layer_id: str) -> ET.Element:
    ml = ET.Element(
        "maplayer",
        type="raster",
        autoRefreshEnabled="0",
        autoRefreshTime="0",
        hasScaleBasedVisibilityFlag="0",
    )
    ET.SubElement(ml, "id").text = layer_id
    ET.SubElement(ml, "datasource").text = datasource
    ET.SubElement(ml, "layername").text = name
    ET.SubElement(ml, "keywordList").append(ET.Element("value"))
    srs_wrap = ET.SubElement(ml, "srs")
    srs_wrap.append(_srs_element())
    ET.SubElement(ml, "provider").text = "gdal"
    return ml


def _opentopomap_layer() -> tuple[str, ET.Element]:
    """XYZ tile basemap layer (rendered bottom, listed last in panel)."""
    layer_id = _layer_id("OpenTopoMap")
    ml = ET.Element(
        "maplayer",
        type="raster",
        autoRefreshEnabled="0",
        autoRefreshTime="0",
        hasScaleBasedVisibilityFlag="0",
    )
    ET.SubElement(ml, "id").text = layer_id
    ET.SubElement(ml, "datasource").text = (
        "type=xyz&zmin=0&zmax=18&url=https://a.tile.opentopomap.org/{z}/{x}/{y}.png"
    )
    ET.SubElement(ml, "layername").text = "OpenTopoMap"
    ET.SubElement(ml, "keywordList").append(ET.Element("value"))
    srs_wrap = ET.SubElement(ml, "srs")
    srs_wrap.append(_epsg3857_srs_element())
    ET.SubElement(ml, "provider").text = "wms"
    return layer_id, ml


def create_event_project(
    event_dir: Path,
    event_id: str,
    bbox: tuple[float, float, float, float],
) -> None:
    """Write event.qgs into event_dir.

    bbox: (lon_min, lat_min, lon_max, lat_max) in WGS84 degrees.
    Layers are referenced by relative path — the project is portable.
    corridors_population.fgb is included only if it already exists (added by script 04).
    """
    lon_min, lat_min, lon_max, lat_max = bbox

    # Build layer definitions in render order (bottom → top)
    layers: list[tuple[str, ET.Element]] = []

    otm_id, otm_layer = _opentopomap_layer()
    layers.append((otm_id, otm_layer))

    pop_id = _layer_id("population")
    layers.append((pop_id, _raster_layer("Population (GPWv4)", "./population.tif", pop_id)))

    if (event_dir / "merit_corridors_pop.fgb").exists():
        fc_id = _layer_id("merit_corridors_pop")
        layers.append(
            (fc_id, _vector_layer("MERIT-Hydro flow path (pop)", "./merit_corridors_pop.fgb", 2, fc_id))
        )
    elif (event_dir / "merit_corridors.fgb").exists():
        fc_id = _layer_id("merit_corridors")
        layers.append(
            (fc_id, _vector_layer("MERIT-Hydro flow path", "./merit_corridors.fgb", 2, fc_id))
        )

    if (event_dir / "hydro_corridors_pop.fgb").exists():
        corr_pop_id = _layer_id("hydro_corridors_pop")
        layers.append(
            (corr_pop_id, _vector_layer("HydroSHEDS flow path (pop)", "./hydro_corridors_pop.fgb", 2, corr_pop_id))
        )
    elif (event_dir / "hydro_corridors.fgb").exists():
        corridors_id = _layer_id("hydro_corridors")
        layers.append(
            (corridors_id, _vector_layer("HydroSHEDS flow path", "./hydro_corridors.fgb", 2, corridors_id))
        )

    point_id = _layer_id("origin")
    layers.append((point_id, _vector_layer("GLOF origin", "./origin.fgb", 0, point_id)))

    # Assemble project
    root = ET.Element("qgis", version="3.30.0", projectname=str(event_id))

    ET.SubElement(root, "homePath", path="")
    ET.SubElement(root, "title")
    ET.SubElement(root, "autotransaction", active="0")
    ET.SubElement(root, "evaluateDefaultValues", active="0")
    ET.SubElement(root, "trust", active="0")
    root.append(_project_crs_element())

    canvas = ET.SubElement(root, "mapcanvas", name="theMapCanvas", annotationsVisible="1")
    ET.SubElement(canvas, "units").text = "degrees"
    extent = ET.SubElement(canvas, "extent")
    ET.SubElement(extent, "xmin").text = str(lon_min)
    ET.SubElement(extent, "ymin").text = str(lat_min)
    ET.SubElement(extent, "xmax").text = str(lon_max)
    ET.SubElement(extent, "ymax").text = str(lat_max)
    ET.SubElement(canvas, "rotation").text = "0"
    dest_srs = ET.SubElement(canvas, "destinationsrs")
    dest_srs.append(_epsg4326_srs_element())
    ET.SubElement(canvas, "rendermaptile").text = "0"

    # layer-tree-group: panel order is reverse of render order (top of panel = topmost layer)
    tree_group = ET.SubElement(
        root, "layer-tree-group",
        checked="Qt::Checked", name="", expanded="1",
    )
    ET.SubElement(tree_group, "custom-order", enabled="0")
    for lid, layer_el in reversed(layers):
        name = layer_el.find("layername").text
        src = layer_el.find("datasource").text
        provider = layer_el.find("provider").text if layer_el.find("provider") is not None else "ogr"
        ET.SubElement(
            tree_group, "layer-tree-layer",
            checked="Qt::Checked", name=name, expanded="1",
            id=lid, providerKey=provider, source=src,
        )

    project_layers = ET.SubElement(root, "projectlayers")
    for _, layer_el in layers:
        project_layers.append(layer_el)

    layer_order = ET.SubElement(root, "layerorder")
    for lid, _ in reversed(layers):
        ET.SubElement(layer_order, "layer", id=lid)

    ET.SubElement(root, "snappingSettings", enabled="0", mode="2", type="1",
                  tolerance="0", units="1", maxScale="0", minScale="0",
                  scaleDependencyMode="0", intersectionSnapping="0",
                  maxScaleCoord="0", self="0")
    ET.SubElement(root, "relations")
    ET.SubElement(root, "polymorphicRelations")
    ET.SubElement(root, "mapViewDocks")
    ET.SubElement(root, "dataDefinedServerProperties")
    ET.SubElement(root, "visibility-presets")
    ET.SubElement(root, "transformContext")
    props = ET.SubElement(root, "properties")
    spatial_ref_sys = ET.SubElement(props, "SpatialRefSys")
    ET.SubElement(spatial_ref_sys, "ProjectionsEnabled", type="int").text = "1"

    tree = ET.ElementTree(root)
    ET.indent(tree, space="  ")

    out_path = event_dir / f"glof_{int(event_id):03d}.qgs"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>\n")
        tree.write(f, encoding="unicode", xml_declaration=False)
