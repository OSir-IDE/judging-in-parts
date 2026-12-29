"""Shared parts of the AmbiFC test: paths, frozen RefNLI components, sampling rules.

The frozen RefNLI runner (c1_j13_runner_v3.py) supplies prompts, model loading, decoding and the output parser, unchanged.
Its own start-up check needs files that are not in the public copy, so the files used here are checked one by one instead.
"""
import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RUNNER_SHA256 = "d206c2013454eed24e60500d18cb5d60abd1f78b21273f1740c08fba023eb1bf"
SOURCES = {
    "test.certain.jsonl": "673223e0f99f20572965ab737dd255a84cf4244dd94f01f524601a063888c992",
    "dev.certain.jsonl": "a99d904610557396ab393bab2ec49d1722511be59b75f40c0b5cd331628e3b05",
}
FORMAT_SOURCE = "train.certain.jsonl"
GOLD = {"supporting": "entailment", "refuting": "contradiction", "neutral": "neutral"}
CLASSES = ("entailment", "contradiction", "neutral")
MODELS = ("qwen2.5_7b_instruct", "llama3.1_8b_instruct", "gemma2_9b_it", "mistral_7b_instruct_v0.3")
CONDITIONS = ("H-matched", "D-matched")
PER_CLASS = 300
FORMAT_ROWS = 20
SALT = "judging-in-parts-ambifc-v1"


class Stop(Exception):
    """An expected stop. The message never contains dataset text or model output."""


def require(condition, message):
    if not condition:
        raise Stop(message)


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def file_sha256(path):
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def write_new(path, text):
    """Write a file that must not exist yet."""
    try:
        with open(path, "x", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
    except FileExistsError:
        raise Stop(f"already exists, not overwritten: {Path(path).name}") from None


def pretty(value):
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def read_jsonl(raw):
    # Split on LF only: texts may contain other Unicode line separators.
    return [json.loads(line) for line in raw.decode("utf-8").split("\n") if line.strip()]


def ask_folder(argument):
    folder = Path(argument or input("AmbiFC data folder: ").strip().strip('"'))
    require(folder.is_dir(), "the data folder does not exist")
    require(not folder.resolve().is_relative_to(ROOT), "the data folder must be outside the repository")
    return folder


# --- Rows and sampling (protocol section 2) ---------------------------------

def premise(row):
    """Page and section titles, a line break, then the non-empty sentences joined by spaces."""
    entity, section = (row.get("entity") or "").strip(), (row.get("section") or "").strip()
    sentences = row["sentences"]
    body = " ".join(text.strip() for text in (sentences[key] for key in sorted(sentences, key=int))
                    if text.strip())
    head = f"Wikipedia page: {entity}." + (f" Section: {section}." if section else "")
    return f"{head}\n{body}" if body and entity else ""


def eligible(rows):
    """Valid rows in fixed random order, without repeated claim-passage pairs."""
    seen, result = set(), []
    for row in rows:
        label = GOLD.get((row.get("labels") or {}).get("passage"))
        pair = (str(row["claim_id"]), str(row["wiki_passage"]))
        text = premise(row)
        if label is None or not text or not row["claim"].strip() or pair in seen:
            continue
        seen.add(pair)
        result.append({"order": sha256("|".join((SALT, *pair)).encode("utf-8")), "claim_id": pair[0],
                       "wiki_passage": pair[1], "page": str(row["wiki_page"]), "gold": label,
                       "hypothesis": row["claim"], "premise": text})
    return sorted(result, key=lambda row: row["order"])


def draw(rows, size, fits):
    """The first `size` rows that fit every model, at most one per page. Returns (rows, number not fitting)."""
    pages, chosen, too_long = set(), [], 0
    for row in rows:
        if len(chosen) == size:
            break
        if row["page"] in pages:
            continue
        if not fits(row):
            too_long += 1
            continue
        pages.add(row["page"])
        chosen.append(row)
    require(len(chosen) == size, f"only {len(chosen)} of {size} rows available")
    return chosen, too_long


# --- Frozen RefNLI components (protocol section 3) --------------------------

def load_runner():
    path = ROOT / "c1_j13_runner_v3.py"
    require(path.is_file() and file_sha256(path) == RUNNER_SHA256, "frozen runner missing or changed")
    spec = importlib.util.spec_from_file_location("c1_frozen_runner", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class Frozen:
    """Prompts, tokenizers, models and parser of the RefNLI test."""

    def __init__(self):
        r = self.r = load_runner()
        protocol, documents = ROOT / "protocol", {}
        for key, name, expected in (
                ("manifest", "j12_prompt_protocol_manifest_v4.json", r.MANIFEST_V4_SHA256),
                ("j13", "j13_preexecution_policy_v1.json", r.J13_V1_JSON_SHA256),
                ("j13_v2", "j13_preexecution_policy_v2.json", r.J13_V2_JSON_SHA256),
                ("j8", "j8_common_backend_policy_v1.json", r.J8_POLICY_SHA256),
                ("j11", "j11_primary_model_set_backend_policy_v2.json", r.J11_POLICY_SHA256)):
            r.verify_exact_hash(protocol / name, expected, name)
            documents[key] = r.read_json(protocol / name)
        r.verify_exact_hash(protocol / "d_rule_truth_table_v1.csv", r.D_RULE_SHA256, "D-rule table")
        truth_rows, truth_lookup = r.load_truth_table(protocol / "d_rule_truth_table_v1.csv")
        family = documents["j11"]["primary_model_family"]
        require(tuple(family["order"]) == MODELS, "unexpected model order")
        self.state = r.FrozenState(root=ROOT, models={m["id"]: m for m in family["models"]},
                                   truth_rows=truth_rows, truth_lookup=truth_lookup, **documents)
        self.templates = {}
        for condition in CONDITIONS:
            path = ROOT / documents["manifest"]["assembled_user_prompt_templates"][condition]["path"]
            r.verify_exact_hash(path, r.PROMPT_HASHES[condition], condition)
            self.templates[condition] = r.prompt_template_text(self.state, condition)
        self.check_report = r.read_json(ROOT / "audit/c1_test_runner_check_report_v1.json")
        self.tools = {}

    def verify_files(self, model_id, weights):
        """The local model files are the ones used in the RefNLI test."""
        from huggingface_hub import constants
        info = self.state.models[model_id]
        folder = (Path(constants.HF_HUB_CACHE) / ("models--" + info["repo_id"].replace("/", "--"))
                  / "snapshots" / info["revision"])
        require(folder.is_dir(), f"{model_id} is not in the local cache")
        require(not os.path.lexists(info["repo_id"]), "a local folder has the name of a model")
        found = {entry.name: file_sha256(entry) for entry in sorted(folder.iterdir())
                 if (entry.suffix == ".safetensors") == weights}
        recorded = self.check_report["llm_weights" if weights else "llm_local_files"][model_id]
        require(found == recorded, f"local files of {model_id} differ from the RefNLI test")

    def tokenizer(self, model_id):
        if model_id not in self.tools:
            self.verify_files(model_id, weights=False)
            info = self.state.models[model_id]
            tokenizer, _, limit, _ = self.r.load_tokenizer_and_config(self.state, info)
            self.tools[model_id] = (tokenizer, limit, self.r.effective_eos_ids(self.state, info))
        return self.tools[model_id]

    def prompt(self, model_id, condition, row):
        """(SHA-256 of the rendered prompt, token IDs, whether prompt plus output fits the context)."""
        tokenizer, limit, _ = self.tokenizer(model_id)
        rendered = self.r.render_user_prompt(tokenizer, self.r.substitute_prompt(self.templates[condition], row))
        ids = self.r.tokenize_rendered(tokenizer, rendered)
        self.r.verify_bos_guardrail(self.state, self.state.models[model_id], ids)
        return self.r.sha256_text(rendered), ids, len(ids) + self.r.MAX_NEW_TOKENS <= limit

    def load(self, model_id):
        self.verify_files(model_id, weights=True)
        return self.r.load_model(self.state, self.state.models[model_id])

    def decode(self, model_id, condition, generated):
        tokenizer, _, eos = self.tokenizer(model_id)
        decoded = self.r.decode_generated_tokens(tokenizer, generated, eos)
        return decoded, self.r.parse_output(condition, decoded["raw_generated_text"], self.state.truth_lookup)


def main_guard(function):
    """Run a script so that an unexpected error never prints dataset text."""
    try:
        function()
    except Stop as stop:
        print("STOP:", stop)
        return 2
    except KeyboardInterrupt:
        print("Interrupted. Run the same command again to continue.")
        return 3
    except Exception as error:
        frame = error.__traceback__
        while frame.tb_next:
            frame = frame.tb_next
        print(f"STOP: {type(error).__name__} in {Path(frame.tb_frame.f_code.co_filename).name}"
              f" line {frame.tb_lineno}")
        return 2
    return 0
