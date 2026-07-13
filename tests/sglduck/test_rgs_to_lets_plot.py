"""Tests for rgs_to_lets_plot (port of test-rgs_to_ggplot2.R).

Grouped by the function under test, mirroring the R suite's
``describe`` blocks: ``TestLetsPlotLayer`` and ``TestLetsPlotFacet`` exercise
the ``lets_plot_layer``/``lets_plot_facet`` builders in isolation, and
``TestRgsToLetsPlot`` covers the assembled figure. Covers the
default-qualifier, scale, qualifier/orientation, facet, and polar coordinate
cases; the labs cases arrive with a follow-up rendering PR.
"""

import pytest

from sglduck.constants import BLANK_AES_COLUMN
from sglduck.pgs import sgl_to_pgs
from sglduck.result_dfs import result_dfs
from sglduck.rgs_to_lets_plot import (
    lets_plot_facet,
    lets_plot_layer,
    rgs_to_lets_plot,
)

POINTS_STMT = """
    visualize
      hp as x,
      mpg as y
    from cars
    using points
"""


def _layer_dict(feature):
    """The primary layer dict from a bare ``lets_plot_layer`` feature.

    Most geoms serialize to a single layer dict. The box geom instead expands
    into a ``feature-list`` (the box plus its outlier points); its first entry
    is the box layer, the analog of the single ggplot2 box layer rsgl inspects.
    """
    spec = feature.as_dict()
    if "feature-list" in spec:
        return spec["feature-list"][0]["layer"]
    return spec


def _first_layer(con, sgl):
    """Build the first layer's lets-plot feature and return (layer dict, df)."""
    pgs = sgl_to_pgs(sgl)
    dfs = result_dfs(pgs, con)
    feature = lets_plot_layer(pgs["layers"][0], dfs[0], pgs.get("scales") or {})
    return _layer_dict(feature), dfs[0]


def _facet(con, sgl):
    """Build the lets-plot facet feature dict from a facet_by statement."""
    pgs = sgl_to_pgs(sgl)
    return lets_plot_facet(pgs["facets"]).as_dict()


def _spec(con, sgl):
    """Assemble the full lets-plot figure and return its serialized dict."""
    pgs = sgl_to_pgs(sgl)
    dfs = result_dfs(pgs, con)
    return rgs_to_lets_plot(pgs, dfs).as_dict()


class TestLetsPlotLayer:
    def test_carries_its_dataframe(self, test_con):
        layer, df = _first_layer(test_con, POINTS_STMT)
        assert list(layer["data"].columns) == list(df.columns)

    def test_aes_mapping(self, test_con):
        layer, _ = _first_layer(test_con, POINTS_STMT)
        assert layer["mapping"] == {"x": "hp", "y": "mpg"}

    def test_mapping_for_cta_generated_columns(self, test_con):
        layer, _ = _first_layer(
            test_con,
            "visualize bin(hp) as x, bin(mpg, 5) as y, count(*) as color "
            "from cars group by bin(hp), bin(mpg, 5) using points "
            "scale by log(y)",
        )
        assert layer["mapping"] == {
            "x": "sglduck.linear.bin.30.hp",
            "y": "sglduck.log.bin.5.mpg",
            "color": "sglduck.count",
        }

    def test_omitted_y_maps_to_blank_column(self, test_con):
        layer, _ = _first_layer(test_con, "visualize mpg as x from cars using points")
        assert layer["mapping"] == {"x": "mpg", "y": BLANK_AES_COLUMN}

    def test_omitted_x_maps_to_blank_column(self, test_con):
        layer, _ = _first_layer(test_con, "visualize mpg as y from cars using points")
        assert layer["mapping"] == {"x": BLANK_AES_COLUMN, "y": "mpg"}

    def test_geom_is_point(self, test_con):
        layer, _ = _first_layer(test_con, POINTS_STMT)
        assert layer["geom"] == "point"

    def test_geom_is_bar(self, test_con):
        layer, _ = _first_layer(
            test_con, "visualize letter as x, number as y from synth using bars"
        )
        assert layer["geom"] == "bar"

    def test_geom_is_line(self, test_con):
        layer, _ = _first_layer(
            test_con, "visualize date as x, pop as y from economics using line"
        )
        assert layer["geom"] == "line"

    def test_geom_is_boxplot(self, test_con):
        layer, _ = _first_layer(
            test_con, "visualize cut as x, price as y from diamonds using boxes"
        )
        assert layer["geom"] == "boxplot"

    def test_identity_stat_without_transformations_or_qualifiers(self, test_con):
        layer, _ = _first_layer(test_con, POINTS_STMT)
        assert layer["stat"] == "identity"

    def test_identity_stat_with_ctas_but_no_qualifiers(self, test_con):
        layer, _ = _first_layer(
            test_con,
            "visualize bin(mpg) as x, count(*) as y from cars "
            "group by bin(mpg) using bars",
        )
        assert layer["stat"] == "identity"

    def test_regression_qualifier_uses_smooth_lm_stat(self, test_con):
        layer, _ = _first_layer(
            test_con, "visualize hp as x, mpg as y from cars using regression line"
        )
        assert layer["stat"] == "smooth"
        assert layer["method"] == "lm"

    def test_box_geom_keeps_default_boxplot_stat(self, test_con):
        # lets-plot leaves the default boxplot stat implicit (no "stat" key); the
        # box geom must not be given a forced identity/smooth stat that overrides it.
        layer, _ = _first_layer(
            test_con, "visualize cut as x, price as y from diamonds using boxes"
        )
        assert "stat" not in layer

    def test_bars_use_default_stacking_position(self, test_con):
        # lets-plot stacks bars by default and leaves the position implicit (no
        # "position" key); only the unstacked qualifier sets it explicitly.
        layer, _ = _first_layer(
            test_con,
            "visualize letter as x, number as y, boolean as color "
            "from synth using bars",
        )
        assert "position" not in layer

    def test_jittered_qualifier_uses_jitter_position(self, test_con):
        layer, _ = _first_layer(
            test_con, "visualize hp as x, mpg as y from cars using jittered points"
        )
        # the jitter is seeded so the plot renders reproducibly
        assert layer["position"] == {"name": "jitter", "seed": 0}

    def test_unstacked_qualifier_uses_identity_position(self, test_con):
        layer, _ = _first_layer(
            test_con,
            "visualize letter as x, number as y, boolean as color "
            "from synth using unstacked bars",
        )
        assert layer["position"] == "identity"

    def test_no_orientation_when_geom_lacks_direction(self, test_con):
        layer, _ = _first_layer(test_con, POINTS_STMT)
        assert "orientation" not in layer

    def test_orientation_present_when_geom_has_direction(self, test_con):
        layer, _ = _first_layer(
            test_con,
            "visualize bin(mpg) as y, count(*) as x from cars using horizontal bars",
        )
        assert layer["orientation"] == "y"

    def test_bar_color_aesthetic_maps_to_fill(self, test_con):
        # bars colour their interior, so color maps onto fill, not the stroke
        layer, _ = _first_layer(
            test_con,
            "visualize letter as x, number as y, boolean as color "
            "from synth using bars",
        )
        assert layer["mapping"].get("fill") == "boolean"
        assert "color" not in layer["mapping"]

    def test_non_bar_color_aesthetic_maps_to_color(self, test_con):
        layer, _ = _first_layer(
            test_con,
            "visualize hp as x, mpg as y, cyl as color from cars using points",
        )
        assert layer["mapping"].get("color") == "cyl"
        assert "fill" not in layer["mapping"]

    def test_line_collects_by_its_color(self, test_con):
        layer, _ = _first_layer(
            test_con, "visualize hp as x, mpg as y, cyl as color from cars using lines"
        )
        assert layer["mapping"]["group"] == ["cyl"]

    def test_collect_by_clause_sets_the_group(self, test_con):
        layer, _ = _first_layer(
            test_con,
            "visualize letter as x, number as y from synth "
            "collect by boolean using lines",
        )
        assert layer["mapping"]["group"] == ["boolean"]

    def test_box_collects_by_its_category(self, test_con):
        layer, _ = _first_layer(
            test_con, "visualize cut as x, price as y from diamonds using boxes"
        )
        assert layer["mapping"]["group"] == ["cut"]

    def test_plain_line_has_no_group(self, test_con):
        layer, _ = _first_layer(
            test_con, "visualize date as x, pop as y from economics using line"
        )
        assert "group" not in layer["mapping"]

    def test_multi_column_collection_groups_by_all_columns(self, test_con):
        # lets-plot's group aesthetic takes a list and groups by the combination
        layer, _ = _first_layer(
            test_con,
            "visualize letter as x, number as y from synth "
            "collect by boolean, day using lines",
        )
        assert set(layer["mapping"]["group"]) == {"boolean", "day"}

    def test_theta_and_r_map_to_x_and_y(self, test_con):
        layer, _ = _first_layer(
            test_con, "visualize hp as theta, mpg as r from cars using points"
        )
        assert layer["mapping"] == {"x": "hp", "y": "mpg"}


class TestLetsPlotFacet:
    _BASE = "visualize letter as x, number as y from synth using points facet by "

    def test_single_default_facet_is_a_column(self, test_con):
        facet = _facet(test_con, self._BASE + "boolean")
        assert facet["x"] == "boolean"
        assert "y" not in facet

    def test_single_horizontal_facet_is_a_column(self, test_con):
        facet = _facet(test_con, self._BASE + "boolean horizontally")
        assert facet["x"] == "boolean"
        assert "y" not in facet

    def test_single_vertical_facet_is_a_row(self, test_con):
        facet = _facet(test_con, self._BASE + "boolean vertically")
        assert facet["y"] == "boolean"
        assert "x" not in facet

    # For two facets, "x" holds the horizontal (column) facet and "y" the vertical
    # (row) facet. The cases mirror test-rgs_to_ggplot2.R.
    @pytest.mark.parametrize(
        "facet_clause,expected_x,expected_y",
        [
            ("letter, boolean", "letter", "boolean"),
            ("letter, boolean horizontally", "boolean", "letter"),
            ("letter, boolean vertically", "letter", "boolean"),
            ("letter horizontally, boolean vertically", "letter", "boolean"),
            ("letter vertically, boolean horizontally", "boolean", "letter"),
        ],
    )
    def test_two_facets_fill_columns_and_rows(
        self, test_con, facet_clause, expected_x, expected_y
    ):
        facet = _facet(test_con, self._BASE + facet_clause)
        assert facet["x"] == expected_x
        assert facet["y"] == expected_y


class TestRgsToLetsPlot:
    def test_single_layer(self, test_con):
        assert len(_spec(test_con, POINTS_STMT)["layers"]) == 1

    def test_top_level_mapping_is_empty(self, test_con):
        assert _spec(test_con, POINTS_STMT)["mapping"] == {}

    def test_multiple_layers_carry_their_own_properties(self, test_con):
        spec = _spec(
            test_con,
            "visualize hp as x, mpg as y, cyl as color from cars using points "
            "layer "
            "visualize hp as x, mpg as y from (select * from cars where cyl = 6) "
            "using regression line "
            "scale by log(x)",
        )
        assert spec["mapping"] == {}
        first, second = spec["layers"]
        assert first["mapping"] == {"x": "hp", "y": "mpg", "color": "cyl"}
        assert first["geom"] == "point"
        assert first["stat"] == "identity"
        assert second["mapping"] == {"x": "hp", "y": "mpg"}
        assert second["geom"] == "line"
        assert second["stat"] == "smooth"
        assert second["method"] == "lm"

    def test_no_scales_without_a_scale_by_clause(self, test_con):
        assert _spec(test_con, POINTS_STMT)["scales"] == []

    def test_scales_from_scale_by_clause(self, test_con):
        scales = _spec(
            test_con,
            "visualize hp as x, mpg as y, cyl as color from cars using points "
            "scale by log(x), linear(color)",
        )["scales"]
        by_aes = {scale["aesthetic"]: scale for scale in scales}
        assert by_aes["x"]["trans"] == "log10"
        assert by_aes["color"]["trans"] == "identity"

    def test_no_polar_coordinates_without_theta(self, test_con):
        assert _spec(test_con, POINTS_STMT).get("coord") is None

    def test_polar_coordinates_for_theta_and_r(self, test_con):
        spec = _spec(test_con, "visualize hp as theta, mpg as r from cars using points")
        assert spec["coord"]["name"] == "polar"

    def test_theta_and_r_map_to_x_and_y_in_polar_coordinates(self, test_con):
        spec = _spec(test_con, "visualize hp as theta, mpg as r from cars using points")
        assert spec["coord"]["theta"] == "x"
        assert spec["layers"][0]["mapping"] == {"x": "hp", "y": "mpg"}

    def test_polar_coordinates_with_multiple_layers(self, test_con):
        spec = _spec(
            test_con,
            "visualize hp as theta, mpg as r from cars using points "
            "layer "
            "visualize hp as theta, mpg as r from cars using regression line",
        )
        assert spec["coord"]["name"] == "polar"
        assert spec["coord"]["theta"] == "x"
        for layer in spec["layers"]:
            assert layer["mapping"]["x"] == "hp"
            assert layer["mapping"]["y"] == "mpg"

    @pytest.mark.parametrize(
        "stmt,blank_axis",
        [
            ("visualize mpg as x from cars using boxes", "y"),
            ("visualize mpg as y from cars using boxes", "x"),
        ],
    )
    def test_unmapped_positional_axis_ticks_are_blanked(
        self, test_con, stmt, blank_axis
    ):
        spec = _spec(test_con, stmt)
        assert spec["theme"][f"axis_ticks_{blank_axis}"] == {"blank": True}

    def test_two_aes_plot_has_no_blank_axis_theme(self, test_con):
        spec = _spec(test_con, POINTS_STMT)
        assert "sglduck.blank" not in spec["layers"][0]["mapping"].values()
        assert spec.get("theme") is None

    def test_no_facet_without_facet_by_clause(self, test_con):
        stmt = "visualize letter as x, number as y from synth using points"
        assert _spec(test_con, stmt).get("facet") is None

    def test_facet_present_when_facet_by_clause_provided(self, test_con):
        spec = _spec(
            test_con,
            "visualize letter as x, number as y from synth using points "
            "facet by boolean",
        )
        assert spec["facet"]["x"] == "boolean"
        assert "y" not in spec["facet"]
