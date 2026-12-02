```python
import unittest
from mcp_server.server import create_server
from core.validacion import obtener_reglas_rutinas

class TestGymCoachMCP(unittest.TestCase):
    def test_reglas(self):
        mcp = create_server(Path("path/to/db"))
        response = mcp.call("gymcoach://reglas")
        self.assertEqual(response["reglas"], obtener_reglas_rutinas())

    def test_plan_semanal(self):
        mcp = create_server(Path("path/to/db"))
        response = mcp.call("gymcoach://plan_semanal(objetivo)", {"objetivo": "AUMENTAR_PESO"})
        self.assertIn("plan", response)

if __name__ == "__main__":
    unittest.main()
```
