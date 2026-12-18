"""Offline API regression checks. Use a disposable PostgreSQL database."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.exceptions import ImproperlyConfigured
from django.core.management.utils import get_random_secret_key
from django.test import SimpleTestCase, TestCase, override_settings
from neo4j import READ_ACCESS
from neo4j.exceptions import ServiceUnavailable

from dj_hetmech.config import database_options, django_settings, graph_uri
from .models import DegreeGroupedPermutation, Metanode, Metapath, Node, PathCount
from .utils import graph_read
from .views import checked_metapath


class SettingsTests(SimpleTestCase):
    @patch("requests.get")
    def test_incomplete_download_is_not_cached(self, get):
        from requests.exceptions import Timeout
        from .management.commands.populate_database import Command

        def interrupted():
            yield b"partial"
            raise Timeout()

        response = get.return_value.__enter__.return_value
        response.iter_content.return_value = interrupted()
        with TemporaryDirectory() as folder:
            target = Path(folder) / "archive"
            with self.assertRaises(Timeout):
                Command.download("https://example.org/archive", target)
            self.assertEqual(list(target.parent.iterdir()), [])
            response.iter_content.return_value = [b"complete"]
            Command.download("https://example.org/archive", target)
            self.assertEqual(target.read_bytes(), b"complete")

    def test_production_defaults(self):
        for bad in ({}, {"DEBUG": "false"}, {"SECRET_KEY": "placeholder"},
                    {"SECRET_KEY": get_random_secret_key(), "ALLOWED_HOSTS": ["*"]}):
            with self.assertRaises(ImproperlyConfigured):
                django_settings(bad, {})
        key = get_random_secret_key()
        self.assertEqual(django_settings({}, {"CONNECTIVITY_SECRET_KEY": key}),
                         (False, key, ["search-api.het.io"]))
        self.assertNotEqual(django_settings({"DEBUG": True}, {})[1],
                            django_settings({"DEBUG": True}, {})[1])

    def test_remote_databases_verify_certificates(self):
        self.assertEqual(database_options({"host": "db.example.org"})["sslmode"], "verify-full")
        self.assertNotIn("sslmode", database_options({"host": "/tmp"}))
        self.assertTrue(graph_uri({}).startswith("bolt+s://"))
        self.assertEqual(graph_uri({"NEO4J_URI": "bolt://127.0.0.1:7687"}), "bolt://127.0.0.1:7687")
        for uri in ("bolt://graph.example.org", "bolt+ssc://graph.example.org"):
            with self.assertRaises(ImproperlyConfigured):
                graph_uri({"NEO4J_URI": uri})

    def test_api_origins_and_methods(self):
        for origin in ("https://search.het.io", "https://example.org"):
            response = self.client.options("/v1/nodes/", HTTP_ORIGIN=origin,
                                           HTTP_ACCESS_CONTROL_REQUEST_METHOD="GET")
            self.assertEqual(response["Access-Control-Allow-Origin"], "*")
            self.assertNotIn("Access-Control-Allow-Credentials", response)
        with override_settings(CORS_ALLOW_ALL_ORIGINS=False, CORS_ALLOWED_ORIGINS=["https://het.io"]):
            self.assertNotIn("Access-Control-Allow-Origin",
                             self.client.get("/v1/", HTTP_ORIGIN="https://example.org"))
        self.assertEqual(self.client.post("/v1/nodes/", {}).status_code, 405)

    @patch("dj_hetmech_app.utils.get_neo4j_driver")
    def test_read_sessions_inherit_server_timeout(self, driver):
        driver.return_value.session.return_value.__enter__.return_value.run.return_value = [{"ok": 1}]
        self.assertEqual(graph_read("RETURN 1 AS ok"), [{"ok": 1}])
        driver.return_value.session.assert_called_once_with(default_access_mode=READ_ACCESS)
        session = driver.return_value.session.return_value.__enter__.return_value
        session.run.assert_called_once_with("RETURN 1 AS ok", None)

    def test_identifier_types(self):
        self.assertEqual(Node(identifier="42", identifier_type="int").get_cast_identifier(), 42)
        with self.assertRaises(ValueError):
            Node(identifier="42", identifier_type="other").get_cast_identifier()


class SearchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        compound = Metanode.objects.create(identifier="Compound", abbreviation="C", n_nodes=1)
        disease = Metanode.objects.create(identifier="Disease", abbreviation="D", n_nodes=1)
        cls.source = Node.objects.create(id=0, metanode=compound, identifier="C0001",
                                         identifier_type="str", name="Example", properties={})
        cls.target = Node.objects.create(id=1, metanode=disease, identifier="D0001",
                                         identifier_type="str", name="Condition", properties={})
        cls.path = Metapath.objects.create(
            abbreviation="CtD", name="treats", source=compound, target=disease,
            length=1, path_count_density=1, path_count_mean=1, path_count_max=1,
            dwpc_raw_mean=1, n_similar=1, p_threshold=1)
        dgp = DegreeGroupedPermutation.objects.create(
            metapath=cls.path, source_degree=1, target_degree=1,
            n_dwpcs=2, n_nonzero_dwpcs=1, nonzero_mean=1, nonzero_sd=0)
        cls.count = PathCount.objects.create(
            pk=7, metapath=cls.path, source=cls.source, target=cls.target,
            dgp=dgp, path_count=1, dwpc=1, p_value=0.1)

    def test_public_client(self):
        self.assertEqual(self.client.get("/v1/node/0").json()["identifier"], "C0001")
        response = self.client.get("/v1/nodes/?search=Ex&other-node=1&metanodes=C,D")
        self.assertEqual(response.json()["results"][0]["metapath_count"], 1)
        self.assertEqual(self.client.get("/v1/nodes/?other-node=0").json()["results"][0]["id"], 1)
        self.assertNotIn("metapath_count", self.client.get("/v1/node/0").json())
        for path in ("/v1/random-node-pair", "/v1/random-node-pair/", "/v1/metapaths/random-nodes/"):
            self.assertEqual(self.client.get(path).status_code, 200)
        PathCount.objects.all().delete()
        self.assertEqual(self.client.get("/v1/random-node-pair").status_code, 404)

    def test_complete_and_inverse(self):
        response = self.client.get("/v1/metapaths/source/1/target/0/?complete")
        self.assertEqual(response.json()["path_counts"][0]["metapath_abbreviation"], "DtC")
        response = self.client.get("/v1/metapaths/source/1/target/0/?complete&limit=0")
        self.assertEqual(response.json()["path_counts"], [])
        PathCount.objects.all().delete()
        response = self.client.get("/v1/metapaths/source/0/target/1/?complete")
        self.assertEqual(response.json()["path_counts"][0]["metapath_abbreviation"], "CtD")

    def test_node_queries_preserve_pagination_and_long_search(self):
        for query in ("limit=100000", "offset=100001", "search=" + "a" * 201,
                      "metanodes=" + "C,D," * 15 + "C"):
            with self.subTest(query=query[:25]):
                self.assertEqual(self.client.get("/v1/nodes/?" + query).status_code, 200)

    def test_invalid_inputs(self):
        for query in ("other-node=bad", "other-node=2147483648", "search=abc&similarity=NaN",
                      "search=abc%00", "metanodes=D%00"):
            with self.subTest(query=query):
                self.assertEqual(self.client.get("/v1/nodes/?" + query).status_code, 400)
        self.assertEqual(self.client.get("/v1/node/2147483648").status_code, 404)
        url = "/v1/metapaths/source/0/target/1/"
        self.assertEqual(self.client.get(url + "?limit=bad").status_code, 400)
        self.assertEqual(self.client.get(url + "?limit=-1&complete").json(), self.client.get(url).json())

    @patch("dj_hetmech_app.utils.paths.graph_read")
    def test_invalid_paths_do_not_reach_graph(self, read):
        base = "/v1/paths/source/0/target/1/metapath/"
        for suffix in ("CtD/?limit=invalid", "CzD/", "DtC/", "CbG/", "C/"):
            with self.subTest(suffix=suffix):
                self.assertEqual(self.client.get(base + suffix).status_code, 400)
        read.assert_not_called()

    @patch("dj_hetmech_app.utils.paths.graph_read", return_value=[])
    def test_large_unlimited_and_on_demand_paths(self, read):
        base = "/v1/paths/source/0/target/1/metapath/"
        PathCount.objects.update(path_count=10_001)
        result = self.client.get(base + "CtD/?limit=100000").json()
        self.assertEqual(result["path_count_info"]["path_count"], 10_001)
        self.assertEqual(read.call_args.args[1]["limit"], 100000)
        result = self.client.get(base + "CtD/?limit=-1").json()
        self.assertIsNone(result["query"]["limit"])
        self.assertNotIn("LIMIT $limit", read.call_args.args[0])
        for abbreviation in ("CpD", "CbGiGiGiGaD"):
            with self.subTest(abbreviation=abbreviation):
                result = self.client.get(base + abbreviation).json()
                self.assertEqual(result["query"]["metapath"], abbreviation)
                self.assertEqual(result["path_count_info"], {})

    def test_directed_abbreviations(self):
        gene = Metanode.objects.create(identifier="Gene", abbreviation="G", n_nodes=2)
        self.path.pk = "Gr>G"
        self.path.source = self.path.target = gene
        self.path.save()
        node = Node(id=2, metanode=gene)
        for abbreviation in ("Gr>G", "G<rG"):
            self.assertEqual(checked_metapath(abbreviation, node, node).abbrev, abbreviation)

    @patch("dj_hetmech_app.utils.paths.graph_read")
    def test_paths_and_metadata_only(self, read):
        row = dict(PC=1, DWPC=1, PDP=1, percent_of_DWPC=100, node_ids=[0, 1], rel_ids=[42])
        read.side_effect = [
            [row.copy()],
            [dict(neo4j_id=0, node_label="Compound", properties={}),
             dict(neo4j_id=1, node_label="Disease", properties={})],
            [dict(neo4j_id=42, rel_type="TREATS_CtD", properties={})],
            [row.copy()],
        ]
        url = "/v1/paths/source/0/target/1/metapath/CtD"
        result = self.client.get(url).json()
        self.assertEqual(result["paths"][0]["node_ids"], [0, 1])
        self.assertEqual(result["relationships"]["42"]["kind"], "treats")
        self.assertEqual(result["nodes"]["0"]["metanode"], "Compound")
        self.assertEqual(result["path_count_info"]["path_count"], 1)
        query, params = read.call_args_list[0].args
        self.assertIn("LIMIT $limit", query)
        self.assertNotIn("C0001", query)
        self.assertEqual(params["source"], "C0001")
        self.assertEqual(params["limit"], 100)
        result = self.client.get(url + "/?limit=0").json()
        self.assertEqual(result["paths"], [])
        self.assertEqual(read.call_args.args[1]["limit"], 1)
        self.assertEqual(read.call_count, 4)

    @patch("dj_hetmech_app.utils.paths.graph_read", side_effect=ServiceUnavailable("private context"))
    def test_graph_error_is_generic(self, read):
        response = self.client.get("/v1/paths/source/0/target/1/metapath/CtD/")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn(b"private context", response.content)

    @patch("dj_hetmech_app.utils.paths.graph_read")
    def test_reverse_complete_result_accepts_stored_id_with_missing_statistics(self, read):
        PathCount.objects.all().delete()
        result = self.client.get("/v1/metapaths/source/1/target/0/?complete").json()
        stored = result["path_counts"][0]["metapath_id"]
        self.assertEqual(stored, "CtD")
        read.side_effect = [[], [{"degree": 2}], [{"degree": 3}]]
        response = self.client.get(f"/v1/paths/source/1/target/0/metapath/{stored}")
        self.assertEqual(response.json()["query"]["metapath"], "DtC")
        self.assertEqual(response.json()["path_count_info"], {})
        self.assertEqual(read.call_args_list[0].args[1]["source"], "D0001")

    @patch("dj_hetmech_app.utils.paths.graph_read", return_value=[])
    def test_zero_and_null_probabilities_have_no_log_score(self, read):
        for probability in (0.0, None):
            PathCount.objects.update(p_value=probability)
            result = self.client.get("/v1/paths/source/0/target/1/metapath/CtD").json()
            self.assertEqual(result["path_count_info"]["p_value"], probability)
            self.assertIsNone(result["query"]["metapath_score"])
