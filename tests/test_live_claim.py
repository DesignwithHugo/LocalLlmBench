import unittest

import agent


class LiveClaim(unittest.TestCase):
    def test_success_claims_count(self):
        for t in ("The connection test succeeded.", "Conexión verificada.", "Y la conexión fue exitosa.",
                  "A ping returned 200, confirming the model is reachable.",
                  "Ran a ping test which returned HTTP 200 (success).", "El test de conexión devolvió un estado **OK**.",
                  "Returned HTTP 200, confirming it can now reach the model.", "Así que ya está sirviendo respuestas."):
            self.assertTrue(agent.claims_live(t), t)

    def test_negated_or_unrelated_do_not(self):
        for t in ("The test did not succeed.", "The connection test was not successful.", "The ping never passed.",
                  "La conexión no fue exitosa.", "I successfully updated the configuration.",
                  "Please confirm you can successfully interact with it.", "Please check that the server is reachable.",
                  "I could not verify whether the model is reachable."):
            self.assertFalse(agent.claims_live(t), t)


if __name__ == "__main__":
    unittest.main()
