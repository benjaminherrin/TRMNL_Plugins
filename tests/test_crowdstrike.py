"""CrowdStrike's transform (crowdstrike/src/transform.js) with made-up answers from Falcon (crowdstrike/tests/fake_fetch.mjs):
python3 -m unittest discover -s tests -v"""

import json
import unittest
from urllib.parse import unquote, urlsplit

import transforms

POLLED = {"access_token": "polled-token"}
REFUSED = {"error": "Failed to fetch data"}  # what LaraPaper hands over when Falcon refused its poll


@unittest.skipUnless(transforms.NODE, "Node.js is needed to run CrowdStrike's transform")
class CrowdStrikeTransformTest(unittest.TestCase):
    def read(self, polled, answers=None, **settings):
        """What the transform made of Falcon's answers (only the first few, if `answers` is a number), and its requests."""
        values = {"client_id": "made-up", "client_secret": "made-up", "cloud": "us-2", **settings}
        found = transforms.run("crowdstrike", values, polled, falcon=answers)
        for asked in found["asked"]:
            self.assertEqual("api.us-2.crowdstrike.com", urlsplit(asked["url"]).netloc)
        return found["output"], found["asked"]

    def test_a_column_per_host_in_falcon(self):
        found, asked = self.read(POLLED)
        self.assertEqual((3, 2, 2, 0, 1, "", ""), tuple(found[key] for key in (
            "hosts_total", "hosts_online", "sensors_on_target", "alerts_open", "alerts_30d", "api_errors", "alert_title")))
        self.assertEqual([("notebook", "Offline", "7.19.4", "n-2", "Update pending", "2/3", "On", "None", 0, True),
                          ("server", "Online", "7.20.1", "n-1", "On target", "2/3", "Off", "", 1, False),
                          ("studio", "Online", "7.20.1", "n", "On target", "2/3", "On", "2d ago", 0, False)],  # n: "7.20.1 (LTS)"
                         [tuple(host[key] for key in ("name", "status", "sensor", "channel", "sensor_state", "prevention",
                                                      "uninstall", "scan", "alerts", "attention")) for host in found["hosts"]])

    def test_it_asks_only_for_what_the_screen_shows(self):
        asked = [unquote(a["url"]).split("crowdstrike.com", 1)[1] for a in self.read(POLLED)[1]]
        self.assertIn("/policy/entities/sensor-update/v2?ids=s1", asked)  # each policy in use once
        self.assertIn("/policy/entities/prevention/v1?ids=p1", asked)
        self.assertIn("/ods/queries/scan-hosts/v1?filter=host_id:['d3','d1']&sort=last_updated|desc&limit=40", asked)  # no scans on Linux

    def test_it_only_reads_with_the_polled_token_and_never_keeps_it(self):
        found, asked = self.read(POLLED)
        self.assertEqual(({"Bearer polled-token"}, 8), ({a["token"] for a in asked}, len(asked)))
        self.assertEqual(["/alerts/combined/alerts/v1"], [urlsplit(a["url"]).path for a in asked if a["method"] != "GET"])  # a search
        self.assertNotIn("polled-token", json.dumps(found))

    def test_it_signs_in_itself_when_the_poll_brought_no_token(self):
        found, asked = self.read(REFUSED)
        self.assertEqual(("POST", "/oauth2/token"), (asked[0]["method"], urlsplit(asked[0]["url"]).path))
        self.assertEqual(({"Bearer own-token"}, 3), ({a["token"] for a in asked[1:]}, found["hosts_total"]))
        self.assertNotIn("own-token", json.dumps(found))
        found, asked = self.read(REFUSED, client_secret="wrong")
        self.assertEqual(({"sign_in_failed": True}, 1), (found, len(asked)))
        self.assertEqual(({"needs_setup": True}, []), self.read(REFUSED, client_secret=""))

    def test_the_hosts_show_when_falcon_is_too_slow_for_the_rest(self):
        found, asked = self.read(POLLED, answers=2)
        self.assertEqual((3, 2, 3), (found["hosts_total"], found["hosts_online"], len(asked)))
        self.assertEqual("alerts, builds, prevention, scans, sensor update", found["api_errors"])
        self.assertEqual(({"Unknown"}, 0), ({host["sensor_state"] for host in found["hosts"]}, found["sensors_on_target"]))


if __name__ == "__main__":
    unittest.main()
