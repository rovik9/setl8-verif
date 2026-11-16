"""Real retained response bytes plus explicitly mutated/synthetic negative cases."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from verifier.archive import export_prefix, verify_prefix
from verifier.config import load, ROOT, normalizer_identity
from verifier.normalize import normalize
from verifier.store import Store
from verifier.util import canonical, digest, strict_json

RETAINED = ROOT/"evidence/warp-retry-20261025T200211Z-875000"
TOKEN_HASH = "e7bae438c065e63cdda882bb8df7865543fbc8e6a3f0a071fbfab5080775ad90"
TICKER_HASH = "2ddb47650bedaecdfc4bebe74abee169e458240b877998893ed37c301bdd0855"


class GmxMetadataV2(unittest.TestCase):
    def setUp(self):
        self.cfg = load(ROOT/"config/correction-2.json")|{"evidence_class":"fixture"}
        self.tokens_raw=(RETAINED/"gmx_tokens-response.json").read_bytes()
        self.tickers_raw=(RETAINED/"gmx_tickers-response.json").read_bytes()
        self.tokens=strict_json(self.tokens_raw)
        self.tickers=strict_json(self.tickers_raw)

    def meta(self, route):
        return {"kind":"response","provider":"gmx","route":route,"status":200,"error":None,
                "recv_ns":"1792958534000000000"}

    def parse_tokens(self, data):
        return normalize(self.meta("tokens"),canonical(data),self.cfg,None)

    def test_retained_actual_wrapper_selects_all_exact_launch_identities(self):
        self.assertEqual(digest(self.tokens_raw),TOKEN_HASH)
        self.assertEqual(digest(self.tickers_raw),TICKER_HASH)
        result,tokens=normalize(self.meta("tokens"),self.tokens_raw,self.cfg,None)
        self.assertEqual(result["issues"],[])
        self.assertEqual(set(tokens),{"BTC","ETH","SOL","GOLD","SILVER","WTIOIL","BRENTOIL","SPY","QQQ"})
        for symbol,token in tokens.items():
            expected=next(t for t in self.tokens["tokens"] if t["symbol"]==symbol)
            self.assertEqual(token,{"address":expected["address"].lower(),"decimals":expected["decimals"]})

    def test_retained_tickers_keep_exact_price_rounding_and_time_semantics(self):
        _,tokens=normalize(self.meta("tokens"),self.tokens_raw,self.cfg,None)
        ref={"capture_seq":"2","body_sha256":TOKEN_HASH,"chain_sha256":"a"*64}
        result,_=normalize(self.meta("tickers"),self.tickers_raw,self.cfg,{"tokens":tokens,"ref":ref})
        self.assertEqual(len(result["samples"]),9)
        self.assertEqual(result["issues"],[])
        # Rational/divmod oracle in this test retains exact integer remainder;
        # no float, medianPrice, timestamp or oracleDecimals substitution.
        for sample in result["samples"]:
            row=next(t for t in self.tickers if t["tokenSymbol"]==sample["symbol"])
            d=tokens[sample["symbol"]]["decimals"]
            quotient,remainder=divmod((int(row["minPrice"])+int(row["maxPrice"]))*10**18,2*10**(30-d))
            self.assertEqual(sample["price_e18"],str(quotient))
            self.assertEqual(sample["provider_time_ns"],str(row["updatedAt"]*10**6))
            self.assertEqual(sample["source_ns"],sample["provider_time_ns"])
            self.assertEqual(sample["metadata_ref"],ref)
            self.assertEqual(sample["instrument"],"gmx:arbitrum:"+row["tokenAddress"].lower())
        by_symbol={s["symbol"]:s["price_e18"] for s in result["samples"]}
        self.assertEqual(by_symbol["BTC"],"80444477311655847500000")
        self.assertEqual(by_symbol["ETH"],"2346071848706314000000")
        self.assertEqual(by_symbol["GOLD"],"4002945000000000000000")

    def test_legacy_array_remains_explicitly_supported_under_v2(self):
        wrapped=self.parse_tokens(self.tokens)
        legacy=self.parse_tokens(self.tokens["tokens"])
        self.assertEqual(wrapped,legacy)

    def test_malformed_or_ambiguous_wrappers_are_durable_failures(self):
        for data in ({},{"data":self.tokens["tokens"]},{"tokens":None},{"tokens":{}},{"tokens":"not an array"},
                     {"tokens":self.tokens["tokens"],"data":self.tokens["tokens"]},42):
            with self.subTest(kind=type(data).__name__):
                result,tokens=self.parse_tokens(data)
                self.assertIsNone(tokens)
                self.assertEqual(result["samples"],[])
                self.assertIn("malformed_response",[i["code"] for i in result["issues"]])
        raw=b'{"tokens":[],"tokens":'+canonical(self.tokens["tokens"])+b'}'
        result,tokens=normalize(self.meta("tokens"),raw,self.cfg,None)
        self.assertIsNone(tokens);self.assertEqual(result["issues"][0]["code"],"malformed_response")

    def test_duplicate_launch_symbol_is_not_selected_or_priced(self):
        data=copy.deepcopy(self.tokens)
        btc=next(t for t in data["tokens"] if t["symbol"]=="BTC")
        data["tokens"].append(copy.deepcopy(btc))
        result,tokens=self.parse_tokens(data)
        self.assertNotIn("BTC",tokens)
        self.assertIn("metadata_identity_missing_or_ambiguous",[i["code"] for i in result["issues"]])
        prices,_=normalize(self.meta("tickers"),self.tickers_raw,self.cfg,{"tokens":tokens,"ref":{}})
        self.assertEqual(len(prices["samples"]),8)
        self.assertTrue(all(s["symbol"]!="BTC" for s in prices["samples"]))

    def test_case_changed_symbol_and_mismatched_address_do_not_alias(self):
        data=copy.deepcopy(self.tokens)
        next(t for t in data["tokens"] if t["symbol"]=="BTC")["symbol"]="btc"
        _,tokens=self.parse_tokens(data)
        self.assertNotIn("BTC",tokens)
        _,tokens=self.parse_tokens(self.tokens)
        tokens["BTC"]["address"]="0x"+"b"*40
        prices,_=normalize(self.meta("tickers"),self.tickers_raw,self.cfg,{"tokens":tokens,"ref":{}})
        self.assertTrue(all(s["symbol"]!="BTC" for s in prices["samples"]))

    def test_invalid_address_and_noninteger_or_out_of_range_decimals_fail(self):
        for field,value in (("address","not-address"),("address",None),("decimals",True),("decimals",8.0),
                            ("decimals",-1),("decimals",31),("decimals","8.0"),("decimals",None)):
            with self.subTest(field=field,value=value):
                data=copy.deepcopy(self.tokens)
                next(t for t in data["tokens"] if t["symbol"]=="BTC")[field]=value
                result,tokens=self.parse_tokens(data)
                self.assertIsNone(tokens)
                self.assertEqual(result["samples"],[])
                self.assertIn("malformed_response",[i["code"] for i in result["issues"]])

    def test_versioned_raw_commit_and_restart_export_replay(self):
        self.assertTrue(normalizer_identity().startswith("setl8-verifier-normalizer-v2:"))
        with tempfile.TemporaryDirectory(prefix="setl8-gmx-v2-",dir=Path(tempfile.gettempdir()).resolve()) as tmp:
            cfg=self.cfg|{"data_dir":str(Path(tmp)/"db")}
            s=Store(cfg)
            try:
                for i,(route,body) in enumerate((("tokens",self.tokens_raw),("tickers",self.tickers_raw))):
                    key="fixture-"+str(i)
                    s.append("start-"+key,{"kind":"request_started","request_id":key,"recv_ns":"1792958534000000000"})
                    s.append(key,self.meta(route)|{"request_id":key},body)
                self.assertEqual(s.cursor(),0)
            finally:s.close()
            s=Store(cfg)
            try:
                s.drain()
                self.assertEqual(s.db.execute("SELECT COUNT(*) FROM samples").fetchone()[0],9)
                out=export_prefix(s,Path(tmp)/"prefix",Path(tmp)/"anchor.sha256")
                self.assertEqual(verify_prefix(Path(tmp)/"prefix",out["manifest_sha256"])["deterministic_replay"],"matched")
            finally:s.close()


if __name__=="__main__":
    unittest.main()
