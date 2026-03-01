from integrate_evidence import integrate_evidence
from compute_composite_risk import compute_composite_risk
from select_escalation import select_escalation
from generate_explanations import generate_explanations

print("Stage‑3 started...")

combined = integrate_evidence()
risk = compute_composite_risk(combined)
escalated = select_escalation(risk)
generate_explanations(escalated)

print("Stage‑3 COMPLETE")