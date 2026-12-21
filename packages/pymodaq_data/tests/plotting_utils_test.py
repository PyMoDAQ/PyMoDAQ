import random

import numpy as np
import pytest

from pymodaq_data.plotting.utils import PlotColors


class TestPlotColor:

    def test_iterable(self):
        with pytest.raises(TypeError):
            pcolor = PlotColors((0, 0, 0))

    def test_get_item(self):
        pcolor = PlotColors()
        rng = random.Random(1234)

        for _ in range(10):
            item = rng.randrange(100)
            color = pcolor[item]
            assert isinstance(color, tuple)
            assert len(color) == 3
            assert pcolor[item] == color
            assert pcolor[item + len(pcolor)] == color

    def test_len(self):
        N = random.Random(1234).randrange(10) + 1
        pcolor = PlotColors([(0, 0, 0) for _ in range(N)])
        assert len(pcolor) == N

    def test_iter(self):
        pcolor = PlotColors()

        array = np.array(pcolor)
        assert array.shape == (len(pcolor), 3)

        colors = [color for color in pcolor]
        assert len(colors) == len(pcolor)
        assert colors == [pcolor[ind] for ind in range(len(pcolor))]
        assert [tuple(row) for row in array.tolist()] == colors
