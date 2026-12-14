"""Offline arithmetic on saved observations; does not run DFT or model inference."""
from pathlib import Path
import json
import numpy as np
ROOT = Path(__file__).resolve().parent

def read(path):
    return json.loads(path.read_text(encoding="utf-8"))

def finite(value):
    array = np.asarray(value, dtype=float)
    if not np.all(np.isfinite(array)):
        raise ValueError("Nonfinite evidence")
    return array

def pair_comparison(old, new):
    for data in (old, new):
        for key in ("near", "far"):
            if not data["rows"][key]["accepted"]:
                raise ValueError("Unaccepted SCF")
    delta = lambda d: float(finite(d["rows"]["far"]["F_ev"]) - finite(d["rows"]["near"]["F_ev"]))
    changes = {}
    for key in ("near", "far"):
        x, y = finite(old["rows"][key]["forces_ev_A"]), finite(new["rows"][key]["forces_ev_A"])
        if x.shape != (31, 3) or y.shape != x.shape:
            raise ValueError("Unexpected force shape")
        changes[key] = float(np.max(np.abs(y-x)))
    df = delta(new)-delta(old)
    return {"delta_F_meV":delta(new)*1000,"previous_delta_F_meV":delta(old)*1000,
            "P25_minus_P21_delta_F_meV":df*1000,
            "max_matched_force_component_change_ev_A":changes,
            "energy_gate_passed":abs(df)<=.002,
            "force_gates_passed":{k:v<=.005 for k,v in changes.items()},
            "numerically_converged_reference":False,"independent_accuracy_established":False}

def derivative_audit(s):
    r=s["reference"]; f=finite(r["forces"]); v=finite(r["virial_ev"])
    if f.shape != (32,3) or v.shape != (3,3): raise ValueError("Unexpected reference shape")
    perm=np.asarray(s["permutation"],dtype=int)
    if sorted(perm.tolist())!=list(range(32)): raise ValueError("Invalid permutation")
    q=finite(s["rotation"])
    if q.shape!=(3,3) or not np.allclose(q@q.T,np.eye(3),atol=1e-12): raise ValueError("Invalid rotation")
    errors={}
    for name, field, expected_f, expected_v in [("translation","translated",f,v),("permutation","permuted",f[perm],v),("rotation","rotated",f@q.T,q@v@q.T)]:
        other=s[field]
        errors[name+"_energy_ev"]=float(abs(finite(r["energy_ev"])-finite(other["energy_ev"])))
        errors[name+"_force_ev_per_angstrom"]=float(np.max(abs(expected_f-finite(other["forces"]))))
        errors[name+"_virial_ev"]=float(np.max(abs(expected_v-finite(other["virial_ev"]))))
    fd=[]
    for x in s["finite_difference_samples"]:
        h=float(finite(x["step_angstrom"]))
        if h<=0: raise ValueError("Nonpositive displacement")
        estimate=-(float(finite(x["plus_energy_ev"]))-float(finite(x["minus_energy_ev"])))/(2*h)
        fd.append(abs(estimate-f[x["atom"],x["component"]]))
    if len(fd)!=6: raise ValueError("Expected six derivative samples")
    errors["force_finite_difference_ev_per_angstrom"]=float(max(fd))
    h=float(finite(s["strain_step"]))
    if h<=0: raise ValueError("Nonpositive strain")
    em,ep=finite(s["strain_energies_ev"])
    errors["virial_energy_derivative_ev"]=float(abs((ep-em)/(2*h)+v[0,0]))
    return errors

def runtime_comparison(old,new):
    if old["model_sha256"]!=new["model_sha256"]: raise ValueError("Model mismatch")
    ref=next(r for r in old["records"] if r["name"]=="P23_near_perturbed")
    force=finite(new["forces_ev_per_angstrom"])
    if force.shape!=(31,3): raise ValueError("Unexpected force shape")
    fmax=float(np.linalg.norm(force,axis=1).max())
    return {"energy_difference_ev":float(finite(new["energy_ev"])-finite(ref["energy_ev"])),
            "new_fmax_ev_A":fmax,"old_fmax_ev_A":ref["fmax_ev_per_angstrom"],
            "fmax_difference_ev_A":fmax-ref["fmax_ev_per_angstrom"],
            "componentwise_force_comparison_available":False,"inference_device":"CPU",
            "GPU_validation":False,"scope":"One identical saved geometry, same model hash; no accuracy claim"}

def main():
    result={"p25":pair_comparison(read(ROOT/"p21/observations.json"),read(ROOT/"p25/observations.json")),
            "p24b":derivative_audit(read(ROOT/"p24b_mlip_derivative_audit/samples.json")),
            "p26":runtime_comparison(read(ROOT/"p23_mlip_perturbation_probe/results.json"),read(ROOT/"p26_hpc6_compatibility_probe/results.json"))}
    print(json.dumps(result,indent=2))
    return result
if __name__=="__main__": main()
