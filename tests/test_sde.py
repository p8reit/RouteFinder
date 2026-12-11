import sys
import unittest
from types import ModuleType
from unittest.mock import Mock, patch

from routefinder.engine import Edge
from routefinder.sde import gate_edges, load_gates


class SDETests(unittest.TestCase):
    def test_normalization(self):
        self.assertEqual(gate_edges([(1, 2), (2, None), (None, 3)]), [Edge(1, 2)])

    def test_load_gates(self):
        package = ModuleType("eve_sde")
        models = ModuleType("eve_sde.models")
        models.Stargate = Mock()
        rows = models.Stargate.objects.values_list.return_value
        rows.iterator.return_value = iter([(1, 2), (2, 1)])
        with patch.dict(sys.modules, {"eve_sde": package, "eve_sde.models": models}):
            self.assertEqual(load_gates(), [Edge(1, 2), Edge(2, 1)])
        models.Stargate.objects.values_list.assert_called_once_with(
            "solar_system_id", "destination_id"
        )
        rows.iterator.assert_called_once_with(chunk_size=2000)
