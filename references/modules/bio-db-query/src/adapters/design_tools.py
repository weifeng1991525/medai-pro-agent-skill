"""
design_tools.py – Local algorithms for siRNA design, primer design (Primer3),
                  and molecular docking preparation (PubChem 3D + AutoDock Vina)
All computations are local – no LLM API calls.
"""
import re
import math
import logging
import subprocess
from typing import Dict, List, Optional, Tuple
from ..db_query_engine import http_get, make_result

logger = logging.getLogger("adapter.design_tools")


# ══════════════════════════════════════════════════════════════════════════════
# siRNA DESIGN  (Reynolds 2004 + Ui-Tei 2004 + Tuschl rules, local)
# ══════════════════════════════════════════════════════════════════════════════
COMPLEMENT = str.maketrans("ACGTacgt", "TGCAtgca")


def _reverse_complement(seq: str) -> str:
    return seq.translate(COMPLEMENT)[::-1]


def _gc_content(seq: str) -> float:
    seq = seq.upper()
    return (seq.count("G") + seq.count("C")) / len(seq) * 100 if seq else 0


def _tm_simple(seq: str) -> float:
    """Simple Tm calculation (Wallace rule for short oligos)."""
    seq = seq.upper()
    a = seq.count("A"); t = seq.count("T")
    g = seq.count("G"); c = seq.count("C")
    if len(seq) < 14:
        return 2 * (a + t) + 4 * (g + c)
    return 64.9 + 41 * (g + c - 16.4) / len(seq)


def _reynolds_score(sense_19: str) -> int:
    """
    Reynolds et al. 2004 – 8-criterion siRNA efficacy scoring.
    Input: 19-nt sense strand (5'→3').
    Returns score 0-8 (higher = more effective).
    """
    s = sense_19.upper()
    if len(s) < 19:
        return 0
    score = 0
    # 1. A/U at position 19 (3' end of sense)
    if s[18] in "AU":
        score += 1
    # 2. G/C at position 1 (5' end of sense)
    if s[0] in "GC":
        score += 1
    # 3. A/U at positions 15-19 (at least 3 A/U in positions 15-19)
    if sum(1 for nt in s[14:19] if nt in "AU") >= 3:
        score += 1
    # 4. No internal repeat / hairpin (GC < 10 in any 5-nt window)
    if not any(sum(1 for nt in s[i:i+5] if nt in "GC") >= 5 for i in range(15)):
        score += 1
    # 5. A at position 3
    if s[2] == "A":
        score += 1
    # 6. A at position 10
    if s[9] == "A":
        score += 1
    # 7. U at position 10
    if s[9] == "U":
        score += 1
    # 8. No G/C at position 19
    if s[18] not in "GC":
        score += 1
    return score


def _ui_tei_rules(sense_19: str) -> Tuple[bool, List[str]]:
    """
    Ui-Tei et al. 2004 – 4 essential rules for functional siRNA.
    Returns (passes_all_rules, list_of_failed_rules).
    """
    s = sense_19.upper()
    failed = []
    # Rule 1: A/U at 5' end of antisense (= position 19 of sense)
    if s[18] not in "AU":
        failed.append("Rule1: 5-end of antisense should be A/U")
    # Rule 2: G/C at 5' end of sense (position 1)
    if s[0] not in "GC":
        failed.append("Rule2: 5-end of sense should be G/C")
    # Rule 3: At least 4 A/U in positions 13-19 of sense
    if sum(1 for nt in s[12:19] if nt in "AU") < 4:
        failed.append("Rule3: Need >=4 A/U in positions 13-19")
    # Rule 4: No internal repeat (no stretch of >=9 identical nt)
    if re.search(r"(.)\1{8,}", s):
        failed.append("Rule4: Internal repeat detected")
    return len(failed) == 0, failed


def _check_off_target_seed(sense_19: str) -> Dict:
    """Basic seed region analysis (positions 2-8 of antisense = guide strand)."""
    antisense = _reverse_complement(sense_19)
    seed = antisense[1:8]  # positions 2-8 of antisense (5'→3')
    gc_seed = _gc_content(seed)
    return {
        "seed_region": seed,
        "seed_gc_content": round(gc_seed, 1),
        "seed_note": "Low GC seed (<50%) reduces off-target risk",
    }


def design_sirna(mrna_sequence: str,
                  n_candidates: int = 5,
                  gc_min: float = 30.0,
                  gc_max: float = 52.0) -> Dict:
    """
    Design siRNA candidates from an mRNA sequence.
    Uses Reynolds + Ui-Tei scoring. Returns top N candidates.

    mrna_sequence: CDS or full mRNA sequence (5'→3')
    n_candidates: number of top candidates to return
    gc_min/gc_max: GC content filter (%)
    """
    seq = mrna_sequence.upper().replace("U", "T")
    if len(seq) < 21:
        return make_result("sirna_design", "local", None, "error",
                           "Sequence too short (need >= 21 nt)")

    candidates = []
    # Slide 21-nt window (19-nt duplex + 2-nt 3' overhang)
    for i in range(len(seq) - 20):
        window = seq[i:i+21]
        sense_19 = window[:19]
        # Skip if contains N
        if "N" in sense_19:
            continue
        # GC filter
        gc = _gc_content(sense_19)
        if not (gc_min <= gc <= gc_max):
            continue
        # Avoid AAAA/TTTT/CCCC/GGGG runs
        if re.search(r"([ATCG])\1{3,}", sense_19):
            continue
        # Avoid 5' G on antisense (reduces RISC loading)
        antisense_19 = _reverse_complement(sense_19)
        if antisense_19[0] == "G":
            continue

        reynolds = _reynolds_score(sense_19)
        ui_tei_pass, ui_tei_failed = _ui_tei_rules(sense_19)
        seed_info = _check_off_target_seed(sense_19)

        # 2-nt 3' overhang (TT or dTdT)
        overhang = seq[i+19:i+21] if i+21 <= len(seq) else "TT"

        candidates.append({
            "position": i + 1,
            "sense_strand_19nt": sense_19,
            "antisense_strand_19nt": antisense_19,
            "sense_with_overhang": sense_19 + overhang.lower(),
            "antisense_with_overhang": antisense_19 + "tt",
            "gc_content": round(gc, 1),
            "reynolds_score": reynolds,
            "ui_tei_pass": ui_tei_pass,
            "ui_tei_failed": ui_tei_failed,
            "seed_region": seed_info["seed_region"],
            "seed_gc": seed_info["seed_gc_content"],
            "tm_sense": round(_tm_simple(sense_19), 1),
            "composite_score": reynolds * 10 + (20 if ui_tei_pass else 0),
        })

    # Sort by composite score
    candidates.sort(key=lambda x: x["composite_score"], reverse=True)
    top = candidates[:n_candidates]

    return make_result("sirna_design", "local", {
        "n_candidates_screened": len(candidates),
        "n_returned": len(top),
        "top_candidates": top,
        "design_rules": {
            "reynolds_2004": "8-criterion scoring (0-8)",
            "ui_tei_2004": "4 essential rules",
            "gc_range": f"{gc_min}-{gc_max}%",
            "overhang": "2-nt 3' dTdT overhang",
        },
        "validation_note": "Validate top candidates with NCBI BLAST for off-target specificity",
        "blast_url": "https://blast.ncbi.nlm.nih.gov/Blast.cgi",
    }, "ok")


# ══════════════════════════════════════════════════════════════════════════════
# PRIMER DESIGN  (Primer3 via primer3-py)
# ══════════════════════════════════════════════════════════════════════════════
def design_primers(template_sequence: str,
                    product_size_min: int = 100,
                    product_size_max: int = 300,
                    tm_opt: float = 60.0,
                    tm_min: float = 57.0,
                    tm_max: float = 63.0,
                    gc_min: float = 40.0,
                    gc_max: float = 60.0,
                    n_return: int = 5,
                    target_region: Optional[Tuple[int, int]] = None) -> Dict:
    """
    Design PCR primers using Primer3 (primer3-py).
    template_sequence: DNA template (5'→3')
    target_region: (start, length) tuple for forced amplification region
    """
    try:
        import primer3
    except ImportError:
        return make_result("primer_design", "local", {
            "error": "primer3-py not installed",
            "install": "pip install primer3-py",
            "alternative": "Use NCBI Primer-BLAST: https://www.ncbi.nlm.nih.gov/tools/primer-blast/",
        }, "error")

    seq_args = {
        "SEQUENCE_ID": "target",
        "SEQUENCE_TEMPLATE": template_sequence.upper(),
    }
    if target_region:
        seq_args["SEQUENCE_TARGET"] = [target_region[0], target_region[1]]

    global_args = {
        "PRIMER_TASK": "generic",
        "PRIMER_PICK_LEFT_PRIMER": 1,
        "PRIMER_PICK_INTERNAL_OLIGO": 0,
        "PRIMER_PICK_RIGHT_PRIMER": 1,
        "PRIMER_OPT_SIZE": 20,
        "PRIMER_MIN_SIZE": 18,
        "PRIMER_MAX_SIZE": 25,
        "PRIMER_OPT_TM": tm_opt,
        "PRIMER_MIN_TM": tm_min,
        "PRIMER_MAX_TM": tm_max,
        "PRIMER_MIN_GC": gc_min,
        "PRIMER_MAX_GC": gc_max,
        "PRIMER_MAX_POLY_X": 4,
        "PRIMER_PRODUCT_SIZE_RANGE": [[product_size_min, product_size_max]],
        "PRIMER_NUM_RETURN": n_return,
        "PRIMER_MAX_SELF_ANY_TH": 45.0,
        "PRIMER_MAX_SELF_END_TH": 35.0,
        "PRIMER_MAX_HAIRPIN_TH": 24.0,
        "PRIMER_EXPLAIN_FLAG": 1,
    }

    try:
        result = primer3.design_primers(seq_args, global_args)
    except Exception as e:
        return make_result("primer_design", "local", None, "error", f"Primer3 error: {e}")

    n_pairs = result.get("PRIMER_PAIR_NUM_RETURNED", 0)
    pairs = []
    for i in range(n_pairs):
        pairs.append({
            "pair_index": i,
            "left_primer": result.get(f"PRIMER_LEFT_{i}_SEQUENCE", ""),
            "right_primer": result.get(f"PRIMER_RIGHT_{i}_SEQUENCE", ""),
            "left_tm": round(result.get(f"PRIMER_LEFT_{i}_TM", 0), 2),
            "right_tm": round(result.get(f"PRIMER_RIGHT_{i}_TM", 0), 2),
            "left_gc": round(result.get(f"PRIMER_LEFT_{i}_GC_PERCENT", 0), 1),
            "right_gc": round(result.get(f"PRIMER_RIGHT_{i}_GC_PERCENT", 0), 1),
            "product_size": result.get(f"PRIMER_PAIR_{i}_PRODUCT_SIZE", 0),
            "pair_penalty": round(result.get(f"PRIMER_PAIR_{i}_PENALTY", 0), 4),
            "left_position": result.get(f"PRIMER_LEFT_{i}", [0, 0]),
            "right_position": result.get(f"PRIMER_RIGHT_{i}", [0, 0]),
        })

    return make_result("primer_design", "local", {
        "n_pairs_returned": n_pairs,
        "primer_pairs": pairs,
        "design_params": {
            "tm_range": f"{tm_min}-{tm_max}°C",
            "gc_range": f"{gc_min}-{gc_max}%",
            "product_size": f"{product_size_min}-{product_size_max} bp",
        },
        "validation_note": "Validate with NCBI Primer-BLAST for specificity",
        "primer_blast_url": "https://www.ncbi.nlm.nih.gov/tools/primer-blast/",
    }, "ok")


# ══════════════════════════════════════════════════════════════════════════════
# MOLECULAR DOCKING PREP  (PubChem 3D download + AutoDock Vina guidance)
# ══════════════════════════════════════════════════════════════════════════════
def docking_prep_ligand(compound_name_or_cid: str,
                         output_dir: str = ".") -> Dict:
    """
    Download 3D SDF from PubChem for molecular docking preparation.
    Returns file path and conversion instructions for AutoDock Vina.
    """
    import os
    # Get CID
    if str(compound_name_or_cid).isdigit():
        cid = str(compound_name_or_cid)
    else:
        search_url = f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/{compound_name_or_cid}/cids/JSON"
        data = http_get(search_url, db_key="pubchem")
        if not data:
            return make_result("docking_prep", compound_name_or_cid, None, "error", "CID not found")
        cids = data.get("IdentifierList", {}).get("CID", [])
        if not cids:
            return make_result("docking_prep", compound_name_or_cid, None, "not_found", "Compound not found")
        cid = str(cids[0])

    # Download 3D SDF
    sdf_url = f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/{cid}/record/SDF?record_type=3d"
    sdf_data = http_get(sdf_url, db_key="pubchem", use_cache=True)

    sdf_path = os.path.join(output_dir, f"ligand_{cid}.sdf")
    if sdf_data and isinstance(sdf_data, str) and len(sdf_data) > 100:
        with open(sdf_path, "w") as f:
            f.write(sdf_data)
        status = "ok"
    else:
        sdf_path = None
        status = "partial"

    return make_result("docking_prep", compound_name_or_cid, {
        "cid": cid,
        "sdf_path": sdf_path,
        "sdf_url": sdf_url,
        "next_steps": {
            "1_convert_to_pdbqt": f"obabel {sdf_path} -O ligand_{cid}.pdbqt --gen3d -h",
            "2_prepare_receptor": "python prepare_receptor4.py -r receptor.pdb -o receptor.pdbqt -A hydrogens",
            "3_run_vina": (
                f"vina --receptor receptor.pdbqt --ligand ligand_{cid}.pdbqt "
                "--center_x X --center_y Y --center_z Z "
                "--size_x 20 --size_y 20 --size_z 20 "
                "--exhaustiveness 8 --out docked.pdbqt"
            ),
            "score_interpretation": {
                "excellent": "< -9 kcal/mol",
                "good": "-7 to -9 kcal/mol",
                "moderate": "-5 to -7 kcal/mol",
            },
        },
        "tools_needed": ["OpenBabel (obabel)", "AutoDock Vina", "MGLTools (prepare_receptor4.py)"],
        "install_openbabel": "conda install -c conda-forge openbabel",
        "install_vina": "conda install -c conda-forge autodock-vina",
    }, status)
