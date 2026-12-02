import numpy as np

from .combinations import candidate_combinations, minimal_candidates, neighbor_donors
from .diffusion import HealthyGraph
from .recordings import DISPLAY, SIGNALS, matrix, partition


def analyze(rows, parameter):
    reference, calibration, pending = partition(rows)
    reference_values = matrix(reference)
    graph = HealthyGraph(reference_values)
    calibration_score, _ = graph.score(matrix(calibration))
    threshold = float(np.quantile(calibration_score, parameter, method="higher"))
    healthy = graph.score(reference_values)[0] <= threshold
    scores, leads = graph.score(matrix(pending))
    output = []
    for row, score, lead in zip(pending, scores, leads):
        decision = "复试" if score > threshold else "可领用"
        item = dict(sample_id=row["sample_id"], pack=row["pack"], channel=row["channel"],
                    score=round(float(score), 5), lead=DISPLAY[SIGNALS[lead]], decision=decision,
                    items=None, item_keys=None, combinations=[], pending_reason=None)
        if decision == "复试":
            values = np.array([row[key] for key in SIGNALS], dtype=float)
            donors = neighbor_donors(graph, healthy, values)
            minimal = minimal_candidates(candidate_combinations(graph, values, donors, threshold))
            item["combinations"] = minimal
            if minimal:
                item["items"] = list(minimal[0]["labels"])
                item["item_keys"] = list(minimal[0]["keys"])
            else:
                item["pending_reason"] = ("没有可试换的健康近邻" if not donors else
                                          "健康近邻下无法用最少项目组合回到复试线")
        output.append(item)
    return dict(rows=output, threshold=round(threshold, 5),
                summary=f"已对 {len(output)} 个待发通道生成复试建议。",
                metrics=[dict(label="健康校准阈值", value=round(threshold, 5)),
                         dict(label="健康校准超阈率", value=round(float(np.mean(calibration_score > threshold)), 5)),
                         dict(label="待发复试通道", value=sum(row["decision"] == "复试" for row in output)),
                         dict(label="可缩项复试通道", value=sum(row["items"] is not None for row in output))],
                notes=["参考图冻结后统一为健康校准包和待发包出分。",
                       "主偏离量用于定位复测项目。",
                       "复试通道给出健康近邻下都能回到复试线的最少项目组合。"])
