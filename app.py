import json
from dataclasses import dataclass
from typing import Dict, List, Optional

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st


st.set_page_config(
    page_title="AI理财极速建档（专业可视化版）",
    page_icon="💰",
    layout="centered"
)

USE_DEEPSEEK = False
DEEPSEEK_API_KEY = "YOUR_DEEPSEEK_API_KEY"
DEEPSEEK_API_URL = "https://api.deepseek.com/chat/completions"
DEEPSEEK_MODEL = "deepseek-chat"

st.markdown("""
<style>
.block-container {
    padding-top: 2rem;
    padding-bottom: 3rem;
    max-width: 980px;
}
.main-title {
    font-size: 2rem;
    font-weight: 700;
    margin-bottom: 0.3rem;
}
.sub-title {
    color: #666;
    font-size: 1rem;
    margin-bottom: 1rem;
}
.card {
    border: 1px solid #eee;
    border-radius: 18px;
    padding: 18px 20px;
    margin: 12px 0;
    background: #ffffff;
    box-shadow: 0 4px 14px rgba(0,0,0,0.04);
}
.card-title {
    font-size: 1.05rem;
    font-weight: 700;
    margin-bottom: 8px;
}
.small-tag {
    display: inline-block;
    padding: 4px 10px;
    border-radius: 999px;
    background: #f5f5f5;
    margin-right: 8px;
    font-size: 0.85rem;
}
.good-tag {
    background: #e8f7ee;
    color: #167c3a;
}
.mid-tag {
    background: #fff6e5;
    color: #9a6700;
}
.bad-tag {
    background: #fdecec;
    color: #b42318;
}
.tip-box {
    border-left: 4px solid #5b8def;
    background: #f6f9ff;
    padding: 12px 14px;
    border-radius: 8px;
    margin: 10px 0 16px 0;
}
</style>
""", unsafe_allow_html=True)


@dataclass
class Question:
    key: str
    title: str
    options: List[str]


BASE_QUESTIONS = [
    Question("income", "你目前月收入大概是？", ["5k以下", "5k–1万", "1万–3万", "3万以上"]),
    Question("debt", "你当前负债压力如何？", ["没有负债", "有少量负债（可承受）", "负债较大（有压力）"]),
    Question("cashflow", "你每个月的资金情况？", ["有结余", "基本持平", "经常不够用"]),
    Question("children", "你是否需要承担子女教育？", ["没有", "有（学前/小学）", "有（中学/大学）"]),
    Question("housing", "你目前的住房状态？", ["无房", "有房无贷款", "有房有贷款"]),
    Question("retirement", "你目前的养老准备情况？", ["没考虑", "有基础社保", "已开始规划"]),
]

BRANCH_CHILDREN = [
    Question("edu_preference", "对孩子未来教育，你更倾向？", ["普通教育", "优质教育", "海外教育"]),
    Question("edu_fund", "你是否已经为教育准备资金？", ["没有", "有一点", "比较充足"]),
]

BRANCH_MORTGAGE = [
    Question("mortgage_pressure", "当前房贷对你来说？", ["压力较小", "可以承受", "压力较大"]),
    Question("mortgage_ratio", "房贷大概占你收入多少？", ["<30%", "30%–50%", ">50%"]),
]

BRANCH_INVEST = [
    Question("invest_exp", "你是否有投资经验？", ["没有", "有一点", "比较熟悉"]),
    Question("invest_type", "你主要投资方式是？", ["存款/理财", "基金", "股票", "多种组合"]),
]

BRANCH_CASH_RISK = [
    Question("pressure_source", "目前资金紧张主要原因？", ["房贷", "日常支出", "消费/负债", "收入不稳定"]),
    Question("emergency_fund", "你目前的应急储备？", ["没有", "<1个月", "3个月左右", "6个月以上"]),
]

BRANCH_RETIREMENT = [
    Question("retire_age", "你预计多少岁退休？", ["55", "60", "65+"]),
    Question("retire_extra", "你是否有额外养老准备？", ["没有", "有一点", "比较完善"]),
]


if "answers" not in st.session_state:
    st.session_state.answers = {}
if "current_step" not in st.session_state:
    st.session_state.current_step = 0
if "submitted" not in st.session_state:
    st.session_state.submitted = False
if "page_mode" not in st.session_state:
    st.session_state.page_mode = "survey"


def get_feedback_message(question_key: str, answer: str) -> str:
    feedback_map = {
        "income": {
            "5k以下": "先把基础现金流稳住很重要，后面我们会优先看你的风险承受能力。",
            "5k–1万": "已经有了不错的起点，接下来重点看你的资金压力和可积累空间。",
            "1万–3万": "收入基础较好，后面更值得关注的是资产效率和长期规划。",
            "3万以上": "你的收入能力很有优势，下一步更关键的是优化结构，而不只是增加收入。"
        },
        "debt": {
            "没有负债": "这很加分，说明你在后续配置上会更灵活。",
            "有少量负债（可承受）": "这是很多人的常见状态，关键是保持节奏可控。",
            "负债较大（有压力）": "别担心，看清压力来源本身就是优化的第一步。"
        },
        "cashflow": {
            "有结余": "很好，有结余意味着你已经具备进一步规划和投资的空间。",
            "基本持平": "这个阶段很常见，后面重点看能不能把“持平”慢慢拉成“有结余”。",
            "经常不够用": "先别焦虑，现金流问题通常最适合优先拆解和解决。"
        },
        "children": {
            "没有": "这样你的财务决策会更灵活，后面可以更多关注自身积累。",
            "有（学前/小学）": "你已经进入家庭责任阶段，提前规划会很有价值。",
            "有（中学/大学）": "这个阶段教育支出更真实，后面分析会更重视这部分压力。"
        },
        "housing": {
            "无房": "无房不代表被动，反而意味着未来规划空间更大。",
            "有房无贷款": "这很有优势，说明你的财务底盘相对稳。",
            "有房有贷款": "有房贷很常见，接下来重点看它对你现金流的影响程度。"
        },
        "retirement": {
            "没考虑": "现在开始规划也完全不晚，很多人都是从这一步起步。",
            "有基础社保": "有基础保障是不错的起点，后面可以继续补强长期准备。",
            "已开始规划": "这很加分，说明你对长期财务安全已经有明确意识。"
        }
    }
    return feedback_map.get(question_key, {}).get(answer, "")


def get_dynamic_questions(answers: Dict[str, str]) -> List[Question]:
    questions = BASE_QUESTIONS.copy()

    if answers.get("children") in ["有（学前/小学）", "有（中学/大学）"]:
        questions.extend(BRANCH_CHILDREN)

    if answers.get("housing") == "有房有贷款":
        questions.extend(BRANCH_MORTGAGE)

    if answers.get("cashflow") == "有结余":
        questions.extend(BRANCH_INVEST)

    if answers.get("cashflow") == "经常不够用":
        questions.extend(BRANCH_CASH_RISK)

    if answers.get("retirement") != "已开始规划":
        questions.extend(BRANCH_RETIREMENT)

    return questions


def score_income(v: str) -> int:
    return {"5k以下": 5, "5k–1万": 10, "1万–3万": 16, "3万以上": 20}.get(v, 0)

def score_debt(v: str) -> int:
    return {"没有负债": 20, "有少量负债（可承受）": 12, "负债较大（有压力）": 4}.get(v, 0)

def score_cashflow(v: str) -> int:
    return {"有结余": 20, "基本持平": 10, "经常不够用": 3}.get(v, 0)

def score_family_pressure(answers: Dict[str, str]) -> int:
    score = 20

    if answers.get("children") == "有（学前/小学）":
        score -= 4
    elif answers.get("children") == "有（中学/大学）":
        score -= 7

    if answers.get("housing") == "有房有贷款":
        score -= 8
    elif answers.get("housing") == "无房":
        score -= 2

    if answers.get("mortgage_pressure") == "压力较大":
        score -= 3
    if answers.get("mortgage_ratio") == ">50%":
        score -= 4
    elif answers.get("mortgage_ratio") == "30%–50%":
        score -= 2

    return max(score, 0)

def score_future_security(answers: Dict[str, str]) -> int:
    score = 20

    if answers.get("retirement") == "没考虑":
        score -= 10
    elif answers.get("retirement") == "有基础社保":
        score -= 4

    if answers.get("retire_extra") == "没有":
        score -= 5
    elif answers.get("retire_extra") == "有一点":
        score -= 2

    if answers.get("emergency_fund") == "没有":
        score -= 6
    elif answers.get("emergency_fund") == "<1个月":
        score -= 4
    elif answers.get("emergency_fund") == "3个月左右":
        score -= 1

    return max(score, 0)

def calculate_total_score(answers: Dict[str, str]) -> Dict[str, int]:
    result = {
        "收入能力因子": score_income(answers.get("income", "")),
        "负债压力因子": score_debt(answers.get("debt", "")),
        "现金流因子": score_cashflow(answers.get("cashflow", "")),
        "家庭责任因子": score_family_pressure(answers),
        "长期保障因子": score_future_security(answers),
    }
    result["总分"] = sum(result.values())
    return result


def get_risk_level(total_score: int) -> str:
    if total_score >= 75:
        return "低风险"
    if total_score >= 50:
        return "中等风险"
    return "高风险"

def get_risk_tag_html(risk_level: str) -> str:
    if risk_level == "低风险":
        return '<span class="small-tag good-tag">低风险</span>'
    if risk_level == "中等风险":
        return '<span class="small-tag mid-tag">中等风险</span>'
    return '<span class="small-tag bad-tag">高风险</span>'

def get_profile(answers: Dict[str, str], total_score: int) -> str:
    if answers.get("debt") == "负债较大（有压力）" and answers.get("cashflow") == "经常不够用":
        return "收支承压型"
    if answers.get("cashflow") == "有结余" and total_score >= 70:
        return "稳健积累型"
    if answers.get("retirement") == "没考虑" and total_score < 65:
        return "保障待完善型"
    return "成长优化型"

def build_risk_points(answers: Dict[str, str]) -> List[str]:
    risks = []
    if answers.get("debt") == "负债较大（有压力）":
        risks.append("当前负债压力较大，需重点关注还款节奏与资金链稳定性。")
    if answers.get("cashflow") == "经常不够用":
        risks.append("现金流偏紧，说明你的抗风险能力仍然较弱。")
    if answers.get("housing") == "有房有贷款" and answers.get("mortgage_ratio") == ">50%":
        risks.append("房贷占收入比例偏高，说明月度财务弹性不足。")
    if answers.get("children") == "有（中学/大学）":
        risks.append("子女教育责任较重，未来阶段性支出压力会持续存在。")
    if answers.get("retirement") == "没考虑":
        risks.append("养老准备不足，长期财务安全边际偏低。")
    if answers.get("emergency_fund") in ["没有", "<1个月"]:
        risks.append("应急储备不足，面对突发事件时缓冲能力有限。")
    if not risks:
        risks.append("当前整体风险可控，但仍建议持续优化财务结构。")
    return risks[:4]

def build_suggestions(answers: Dict[str, str]) -> List[str]:
    suggestions = []
    if answers.get("debt") == "负债较大（有压力）":
        suggestions.append("优先处理高压力负债，避免继续增加刚性还款负担。")
    if answers.get("cashflow") == "经常不够用":
        suggestions.append("建议优先梳理支出结构，先把现金流从紧张状态拉回到可控状态。")
    if answers.get("cashflow") == "有结余" and answers.get("invest_exp") in ["没有", "有一点"]:
        suggestions.append("在保留应急资金的前提下，可从低波动投资方式开始建立基础配置。")
    if answers.get("children") in ["有（学前/小学）", "有（中学/大学）"] and answers.get("edu_fund") == "没有":
        suggestions.append("建议尽早建立教育专项资金账户，降低未来集中支付压力。")
    if answers.get("retirement") == "没考虑":
        suggestions.append("养老规划建议尽快启动，先明确退休时间与基础保障缺口。")
    if answers.get("housing") == "无房":
        suggestions.append("如有未来购房目标，建议提前建立首付储备计划。")
    if len(suggestions) < 3:
        suggestions.append("建议定期复盘收入、负债、储蓄与保障情况，持续优化财务结构。")
    return suggestions[:3]

def factor_comment(factor: str, score: int) -> str:
    if score >= 16:
        level = "较强"
    elif score >= 10:
        level = "中等"
    else:
        level = "偏弱"
    mapping = {
        "收入能力因子": f"该维度表现{level}，说明当前收入基础对财务运行提供了一定支撑。",
        "负债压力因子": f"该维度表现{level}，反映当前负债压力对财务结构的影响程度。",
        "现金流因子": f"该维度表现{level}，说明短期流动性与月度资金周转状况。",
        "家庭责任因子": f"该维度表现{level}，体现了子女教育与住房责任带来的中长期压力。",
        "长期保障因子": f"该维度表现{level}，反映养老准备与未来保障能力的完整程度。"
    }
    return mapping.get(factor, "")

def generate_local_report(answers: Dict[str, str], score_result: Dict[str, int]) -> Dict[str, object]:
    total_score = score_result["总分"]
    risk_level = get_risk_level(total_score)
    profile = get_profile(answers, total_score)

    if total_score >= 75:
        summary = "你的整体财务状态较稳健，已经具备一定积累与规划基础。"
    elif total_score >= 50:
        summary = "你的财务状态处于可优化阶段，当前更重要的是改善结构，而不是盲目扩张。"
    else:
        summary = "你的财务状态存在明显压力，建议先处理现金流与负债问题。"

    return {
        "总分": total_score,
        "风险等级": risk_level,
        "用户画像": profile,
        "核心结论": summary,
        "风险提示": build_risk_points(answers),
        "建议": build_suggestions(answers),
    }


def build_core_indicator_table(answers: Dict[str, str]) -> pd.DataFrame:
    rows = [
        ["收入水平", answers.get("income", "-"), "反映基础收入能力", "低" if answers.get("income") in ["1万–3万", "3万以上"] else "中"],
        ["负债压力", answers.get("debt", "-"), "反映当前杠杆与还款压力", "高" if answers.get("debt") == "负债较大（有压力）" else "中" if answers.get("debt") == "有少量负债（可承受）" else "低"],
        ["现金流状态", answers.get("cashflow", "-"), "反映短期流动性与月度平衡能力", "高" if answers.get("cashflow") == "经常不够用" else "中" if answers.get("cashflow") == "基本持平" else "低"],
        ["子女教育责任", answers.get("children", "-"), "反映家庭中长期教育支出责任", "中" if answers.get("children") != "没有" else "低"],
        ["房产状态", answers.get("housing", "-"), "反映住房稳定性与贷款负担情况", "中" if answers.get("housing") == "有房有贷款" else "低"],
        ["养老准备", answers.get("retirement", "-"), "反映长期保障与退休准备水平", "高" if answers.get("retirement") == "没考虑" else "中"],
    ]
    return pd.DataFrame(rows, columns=["指标", "当前状态", "结果判断", "风险等级"])

def build_factor_score_table(score_result: Dict[str, int]) -> pd.DataFrame:
    rows = []
    for k, v in score_result.items():
        if k == "总分":
            continue
        rows.append([k, f"{v}/20", factor_comment(k, v)])
    return pd.DataFrame(rows, columns=["因子", "分值", "说明"])

def build_risk_priority_table(answers: Dict[str, str]) -> pd.DataFrame:
    rows = []
    if answers.get("debt") == "负债较大（有压力）":
        rows.append(["负债风险", "当前负债压力偏大", "高", "优先压降高压力负债"])
    if answers.get("cashflow") == "经常不够用":
        rows.append(["现金流风险", "月度资金周转偏紧", "高", "先恢复现金流平衡"])
    if answers.get("housing") == "有房有贷款":
        rows.append(["房贷压力", "住房贷款占用中长期现金流", "中", "关注月供与收入占比"])
    if answers.get("children") in ["有（学前/小学）", "有（中学/大学）"]:
        rows.append(["教育支出风险", "子女教育责任可能形成长期支出压力", "中", "建立教育专项储备"])
    if answers.get("retirement") == "没考虑":
        rows.append(["养老准备不足", "长期保障体系尚未形成", "中", "尽快启动养老规划"])
    if answers.get("emergency_fund") in ["没有", "<1个月"]:
        rows.append(["应急储备不足", "突发事件缓冲能力偏弱", "高", "建立3–6个月应急金"])
    if not rows:
        rows.append(["综合风险", "当前主要风险整体可控", "低", "维持现有节奏并持续复盘"])
    return pd.DataFrame(rows, columns=["风险项", "风险说明", "优先级", "建议动作"])

def build_summary_table(score_result: Dict[str, int]) -> pd.DataFrame:
    cash = score_result["现金流因子"]
    debt = score_result["负债压力因子"]
    family = score_result["家庭责任因子"]
    future = score_result["长期保障因子"]

    rows = [
        ["短期流动性", "良好" if cash >= 16 else "一般" if cash >= 10 else "偏弱", "反映月度结余与现金周转能力"],
        ["中期稳定性", "良好" if debt >= 16 else "一般" if debt >= 10 else "偏弱", "反映负债对财务结构的影响程度"],
        ["家庭责任压力", "偏高" if family < 10 else "中等" if family < 16 else "较低", "反映教育与住房责任的持续影响"],
        ["长期保障能力", "良好" if future >= 16 else "一般" if future >= 10 else "偏弱", "反映养老与未来准备的完整度"],
        ["综合财务健康", "较稳健" if score_result["总分"] >= 75 else "可优化" if score_result["总分"] >= 50 else "需重点改善", "综合反映当前财务状态"],
    ]
    return pd.DataFrame(rows, columns=["模块", "状态", "诊断结果"])


def get_core_indicator_conclusion(answers: Dict[str, str]) -> str:
    return "从核心指标来看，当前用户具备一定收入基础，但负债、现金流、家庭责任与长期保障之间仍需进一步平衡，因此整体呈现出“基础已建立、结构待优化”的状态。"

def get_factor_conclusion(score_result: Dict[str, int]) -> str:
    scores = {k: v for k, v in score_result.items() if k != "总分"}
    strongest = max(scores, key=scores.get)
    weakest = min(scores, key=scores.get)
    return f"五维因子评分显示，当前优势主要集中在“{strongest}”，而相对短板集中在“{weakest}”，说明后续优化重点应放在薄弱因子的改善上，而不是单纯追求单项提升。"

def get_risk_priority_conclusion() -> str:
    return "风险识别结果表明，当前最值得优先处理的是影响现金流安全与长期责任安排的风险项，建议先解决高优先级压力，再逐步推进教育、养老等中长期目标规划。"

def get_summary_conclusion(score_result: Dict[str, int]) -> str:
    total = score_result["总分"]
    if total >= 75:
        return "综合诊断结果显示，当前财务状态较为稳健，后续重点应放在目标管理和长期资产配置上。"
    elif total >= 50:
        return "综合诊断结果显示，当前财务状态具备基础，但尚未形成足够清晰的长期保障与责任平衡结构。"
    else:
        return "综合诊断结果显示，当前财务状态存在较明显短板，建议优先修复现金流和负债问题，再推进中长期规划。"


def build_factor_radar_chart(score_result: Dict[str, int]):
    factors = [k for k in score_result.keys() if k != "总分"]
    values = [score_result[k] for k in factors]
    factors_closed = factors + [factors[0]]
    values_closed = values + [values[0]]

    factor_desc = {
        "收入能力因子": "反映当前收入水平对财务系统的支撑能力",
        "负债压力因子": "反映负债规模与还款压力对财务健康的影响",
        "现金流因子": "反映短期资金周转与月度结余能力",
        "家庭责任因子": "反映子女教育、住房等家庭责任带来的支出压力",
        "长期保障因子": "反映养老、应急储备与未来保障准备情况"
    }

    hover_text = [f"{f}<br>得分：{score_result[f]}/20<br>{factor_desc.get(f, '')}" for f in factors]
    hover_text_closed = hover_text + [hover_text[0]]

    fig = go.Figure()
    fig.add_trace(go.Scatterpolar(
        r=values_closed,
        theta=factors_closed,
        fill='toself',
        name='当前得分',
        hovertext=hover_text_closed,
        hoverinfo='text'
    ))
    fig.update_layout(
        polar=dict(radialaxis=dict(visible=True, range=[0, 20])),
        showlegend=False,
        height=500,
        margin=dict(l=40, r=40, t=50, b=40),
        title="五维因子雷达图"
    )
    return fig

def build_factor_bar_chart(score_result: Dict[str, int]):
    factors = [k for k in score_result.keys() if k != "总分"]
    values = [score_result[k] for k in factors]
    factor_desc = {
        "收入能力因子": "收入基础与增长空间",
        "负债压力因子": "当前负债可承受程度",
        "现金流因子": "月度结余与短期流动性",
        "家庭责任因子": "教育与住房责任压力",
        "长期保障因子": "养老与风险缓冲能力"
    }
    df = pd.DataFrame({
        "因子": factors,
        "得分": values,
        "说明": [factor_desc.get(f, "") for f in factors]
    })
    fig = px.bar(df, x="因子", y="得分", hover_data=["说明"], text="得分", title="五维因子得分对比")
    fig.update_layout(yaxis=dict(range=[0, 20]), height=450, margin=dict(l=30, r=30, t=50, b=30))
    fig.update_traces(textposition="outside")
    return fig

def build_target_line_chart(score_result: Dict[str, int]):
    factors = [k for k in score_result.keys() if k != "总分"]
    current_values = [score_result[k] for k in factors]
    target_values = [16, 16, 16, 16, 16]
    warning_values = [8, 8, 8, 8, 8]

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=factors, y=current_values, mode='lines+markers', name='当前状态',
                             hovertemplate='因子：%{x}<br>当前得分：%{y}/20<extra></extra>'))
    fig.add_trace(go.Scatter(x=factors, y=target_values, mode='lines+markers', name='建议目标线',
                             hovertemplate='因子：%{x}<br>建议目标：%{y}/20<extra></extra>'))
    fig.add_trace(go.Scatter(x=factors, y=warning_values, mode='lines+markers', name='风险警戒线',
                             hovertemplate='因子：%{x}<br>警戒值：%{y}/20<extra></extra>'))
    fig.update_layout(
        title="财务因子提升路径图",
        yaxis=dict(range=[0, 20], title="分值"),
        xaxis=dict(title="因子"),
        height=450,
        margin=dict(l=30, r=30, t=50, b=30),
        hovermode="x unified"
    )
    return fig

FACTOR_DETAIL_MAP = {
    "收入能力因子": "该因子主要反映用户当前收入水平及其对整体财务系统的支撑能力，分值越高，说明其积累和后续规划空间越大。",
    "负债压力因子": "该因子主要反映当前负债水平及其对现金流和财务稳定性的影响，分值越低，通常意味着还款压力越明显。",
    "现金流因子": "该因子反映月度结余与资金周转能力，是衡量短期财务健康的重要指标。",
    "家庭责任因子": "该因子体现子女教育、住房责任等中长期支出压力，分值越低，说明家庭责任对财务结构的影响越大。",
    "长期保障因子": "该因子体现养老、应急储备等长期保障准备情况，分值越高，说明未来财务安全边际越充分。"
}


def generate_deepseek_report(answers: Dict[str, str], score_result: Dict[str, int]) -> Optional[str]:
    prompt = f"""
你是专业的个人财务分析顾问。
请根据以下用户问卷答案和评分结果，生成一份专业、结构化、简洁且易懂的财务报告。

【用户答案】
{json.dumps(answers, ensure_ascii=False, indent=2)}

【评分结果】
{json.dumps(score_result, ensure_ascii=False, indent=2)}

请按以下结构输出：
1. 财务画像
2. 核心结论
3. 风险提示（3条以内）
4. 因子分析简述
5. 参考建议（3条以内）

要求：
- 语言专业但不生硬
- 可以适度鼓励用户
- 不编造具体金额
- 不使用 markdown 表格
"""
    headers = {
        "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": DEEPSEEK_MODEL,
        "messages": [
            {"role": "system", "content": "你是专业的个人财务分析顾问。"},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.7,
    }
    try:
        response = requests.post(DEEPSEEK_API_URL, headers=headers, json=payload, timeout=60)
        response.raise_for_status()
        data = response.json()
        return data["choices"][0]["message"]["content"]
    except Exception as e:
        return f"DeepSeek 调用失败：{e}"


# ========= 新增：完整资产负债表估算逻辑 =========
BALANCE_TEMPLATE = [
    ("资产", "流动性资产", "现金"),
    ("资产", "流动性资产", "货币基金/活期"),
    ("资产", "流动性资产", "其他流动性存款"),
    ("资产", "投资性资产", "定期存款"),
    ("资产", "投资性资产", "外币存款"),
    ("资产", "投资性资产", "股票投资"),
    ("资产", "投资性资产", "债券投资"),
    ("资产", "投资性资产", "基金投资"),
    ("资产", "投资性资产", "投资性房地产"),
    ("资产", "投资性资产", "其他投资性资产"),
    ("资产", "自用性资产", "自用房产"),
    ("资产", "自用性资产", "自用汽车"),
    ("资产", "自用性资产", "其他自用性资产"),
    ("资产", "其他资产", "其他资产"),
    ("负债", "流动性负债", "信用卡负债"),
    ("负债", "流动性负债", "小额消费信贷"),
    ("负债", "流动性负债", "其他流动性负债"),
    ("负债", "投资性负债", "金融投资借款"),
    ("负债", "投资性负债", "实业投资借款"),
    ("负债", "投资性负债", "投资性房地产贷款"),
    ("负债", "投资性负债", "其他投资性负债"),
    ("负债", "自用性负债", "自住房按揭贷款"),
    ("负债", "自用性负债", "自用车按揭贷款"),
    ("负债", "自用性负债", "其他自用性负债"),
    ("负债", "其他负债", "其他负债"),
]

def income_mid_value(label: str) -> int:
    return {
        "5k以下": 2500,
        "5k–1万": 7500,
        "1万–3万": 20000,
        "3万以上": 40000,
    }.get(label, 10000)

def estimate_financial_base(answers: Dict[str, str]) -> Dict[str, float]:
    monthly_income = income_mid_value(answers.get("income", ""))
    annual_income = monthly_income * 12

    if answers.get("cashflow") == "有结余":
        liquid_multiple = 0.9
    elif answers.get("cashflow") == "基本持平":
        liquid_multiple = 0.45
    else:
        liquid_multiple = 0.15

    liquid_assets = annual_income * liquid_multiple

    if answers.get("housing") == "有房无贷款":
        house_value = annual_income * 8
        mortgage_value = 0
    elif answers.get("housing") == "有房有贷款":
        house_value = annual_income * 8
        ratio_map = {"<30%": 2.5, "30%–50%": 4.0, ">50%": 5.5}
        mortgage_value = annual_income * ratio_map.get(answers.get("mortgage_ratio"), 4.0)
    else:
        house_value = 0
        mortgage_value = 0

    car_value = annual_income * 0.6 if monthly_income >= 7500 else annual_income * 0.25

    if answers.get("cashflow") == "有结余":
        invest_multiple = 0.8 if answers.get("invest_exp") in ["有一点", "比较熟悉"] else 0.35
    else:
        invest_multiple = 0.15 if answers.get("cashflow") == "基本持平" else 0.03

    invest_assets = annual_income * invest_multiple

    if answers.get("retirement") == "已开始规划":
        other_assets = annual_income * 0.25
    elif answers.get("retirement") == "有基础社保":
        other_assets = annual_income * 0.12
    else:
        other_assets = annual_income * 0.05

    if answers.get("debt") == "没有负债":
        current_debt = 0
    elif answers.get("debt") == "有少量负债（可承受）":
        current_debt = annual_income * 0.35
    else:
        current_debt = annual_income * 0.9

    return {
        "monthly_income": monthly_income,
        "annual_income": annual_income,
        "liquid_assets": liquid_assets,
        "invest_assets": invest_assets,
        "house_value": house_value,
        "car_value": car_value,
        "other_assets": other_assets,
        "mortgage_value": mortgage_value,
        "current_debt": current_debt,
    }

def allocate_assets_liabilities(answers: Dict[str, str]) -> pd.DataFrame:
    base = estimate_financial_base(answers)

    liquid_assets = base["liquid_assets"]
    invest_assets = base["invest_assets"]
    house_value = base["house_value"]
    car_value = base["car_value"]
    other_assets = base["other_assets"]
    mortgage_value = base["mortgage_value"]
    current_debt = base["current_debt"]

    invest_type = answers.get("invest_type", "")
    pressure_source = answers.get("pressure_source", "")

    # 资产分配
    asset_values = {
        "现金": liquid_assets * 0.35,
        "货币基金/活期": liquid_assets * 0.35,
        "其他流动性存款": liquid_assets * 0.30,

        "定期存款": invest_assets * (0.35 if invest_type in ["存款/理财", ""] else 0.10),
        "外币存款": invest_assets * 0.03,
        "股票投资": invest_assets * (0.35 if invest_type in ["股票", "多种组合"] else 0.05),
        "债券投资": invest_assets * 0.10,
        "基金投资": invest_assets * (0.35 if invest_type in ["基金", "多种组合"] else 0.12),
        "投资性房地产": invest_assets * 0.03,
        "其他投资性资产": invest_assets * 0.04,

        "自用房产": house_value,
        "自用汽车": car_value,
        "其他自用性资产": base["annual_income"] * 0.12,
        "其他资产": other_assets,
    }

    # 负债分配
    if current_debt == 0:
        credit_card = 0
        consumer = 0
        other_current = 0
    else:
        if pressure_source == "消费/负债":
            credit_card = current_debt * 0.35
            consumer = current_debt * 0.45
            other_current = current_debt * 0.20
        elif pressure_source == "房贷":
            credit_card = current_debt * 0.20
            consumer = current_debt * 0.20
            other_current = current_debt * 0.60
        else:
            credit_card = current_debt * 0.40
            consumer = current_debt * 0.30
            other_current = current_debt * 0.30

    liability_values = {
        "信用卡负债": credit_card,
        "小额消费信贷": consumer,
        "其他流动性负债": other_current,
        "金融投资借款": 0,
        "实业投资借款": 0,
        "投资性房地产贷款": 0,
        "其他投资性负债": 0,
        "自住房按揭贷款": mortgage_value,
        "自用车按揭贷款": car_value * 0.3 if base["monthly_income"] >= 10000 else 0,
        "其他自用性负债": 0,
        "其他负债": 0,
    }

    total_assets = sum(asset_values.values())
    total_liabilities = sum(liability_values.values())

    rows = []
    for cat, lvl1, lvl2 in BALANCE_TEMPLATE:
        if cat == "资产":
            value = asset_values.get(lvl2, 0)
            pct = value / total_assets if total_assets > 0 else 0
        else:
            value = liability_values.get(lvl2, 0)
            pct = value / total_liabilities if total_liabilities > 0 else 0

        if lvl2 == "自用房产" and value > 0:
            reason = "根据住房状态自动估算房产价值"
        elif lvl2 == "自住房按揭贷款" and value > 0:
            reason = "根据有房有贷及房贷占比自动估算"
        elif lvl2 in ["信用卡负债", "小额消费信贷", "其他流动性负债"] and value > 0:
            reason = "根据负债压力与资金紧张来源联动估算"
        elif lvl2 in ["股票投资", "基金投资", "定期存款"] and value > 0:
            reason = "根据现金流与投资经验/投资类型联动估算"
        elif value > 0:
            reason = "根据收入中位值与相关选项自动推算"
        else:
            reason = "当前问卷条件下未形成明显配置"

        rows.append([
            cat,
            lvl1,
            lvl2,
            round(value, 2),
            f"{pct:.1%}",
            reason
        ])

    df = pd.DataFrame(rows, columns=["AFP家财分类", "一级分类", "二级分类", "估算金额（元）", "占比", "形成依据"])
    return df

def build_simple_finance_profile_table(answers: Dict[str, str], report: Dict[str, object]) -> pd.DataFrame:
    rows = [
        ["财务画像", report["用户画像"]],
        ["风险等级", report["风险等级"]],
        ["财务健康评分", f"{report['总分']}/100"],
        ["月收入区间", answers.get("income", "待补充")],
        ["负债状态", answers.get("debt", "待补充")],
        ["现金流状态", answers.get("cashflow", "待补充")],
        ["子女教育责任", answers.get("children", "待补充")],
        ["住房状态", answers.get("housing", "待补充")],
        ["养老准备", answers.get("retirement", "待补充")],
    ]
    return pd.DataFrame(rows, columns=["档案字段", "当前结果"])


st.markdown('<div class="main-title">💰 60秒生成你的财务健康报告（专业可视化版）</div>', unsafe_allow_html=True)
st.markdown('<div class="sub-title">动态问卷 + 规则评分 + 结构化财务分析 + 财富档案与完整资产负债表</div>', unsafe_allow_html=True)


if st.session_state.page_mode == "survey":
    st.markdown("""
    <div class="card">
        <div class="card-title">完成后你将获得</div>
        <div>✔ 财务健康评分</div>
        <div>✔ 风险等级与用户画像</div>
        <div>✔ 核心指标表与五维因子分析</div>
        <div>✔ 雷达图、柱状图与提升路径图</div>
        <div>✔ 已形成的财富档案（简版）</div>
        <div>✔ 已形成的完整资产负债表（自动估算版）</div>
    </div>
    """, unsafe_allow_html=True)

    answers = st.session_state.answers
    questions = get_dynamic_questions(answers)

    total_questions = len(questions)
    current_index = st.session_state.current_step
    progress = min((current_index + 1) / max(total_questions, 1), 1.0)

    st.progress(progress)
    st.write(f"**当前进度：{min(current_index + 1, total_questions)}/{total_questions}**")

    if current_index < total_questions:
        current_question = questions[current_index]

        if current_index > 0:
            prev_question = questions[current_index - 1]
            prev_answer = answers.get(prev_question.key)
            if prev_answer:
                feedback = get_feedback_message(prev_question.key, prev_answer)
                if feedback:
                    st.markdown(f'<div class="tip-box">{feedback}</div>', unsafe_allow_html=True)

        st.markdown(f'<div class="card"><div class="card-title">第 {current_index + 1} 题</div></div>', unsafe_allow_html=True)

        selected = st.radio(current_question.title, current_question.options, key=f"q_{current_question.key}")

        col1, col2 = st.columns(2)
        with col1:
            if current_index > 0 and st.button("上一步", use_container_width=True):
                st.session_state.current_step -= 1
                st.rerun()
        with col2:
            if current_index < total_questions - 1:
                if st.button("下一步", use_container_width=True):
                    answers[current_question.key] = selected
                    st.session_state.answers = answers
                    st.session_state.current_step += 1
                    st.rerun()
            else:
                if st.button("生成专业报告", use_container_width=True):
                    answers[current_question.key] = selected
                    st.session_state.answers = answers
                    st.session_state.submitted = True
                    st.session_state.page_mode = "report"
                    st.rerun()


if st.session_state.page_mode == "report":
    answers = st.session_state.answers
    score_result = calculate_total_score(answers)
    report = generate_local_report(answers, score_result)

    col1, col2 = st.columns([1.2, 1])
    with col1:
        st.markdown(f"""
        <div class="card">
            <div class="card-title">核心结果总览</div>
            <div style="font-size:2rem;font-weight:700;">{report['总分']}/100</div>
            <div style="margin-top:8px;">{get_risk_tag_html(report['风险等级'])}<span class="small-tag">{report['用户画像']}</span></div>
            <div style="margin-top:12px;">{report['核心结论']}</div>
        </div>
        """, unsafe_allow_html=True)
    with col2:
        st.markdown('<div class="card"><div class="card-title">五维评分</div></div>', unsafe_allow_html=True)
        for k, v in score_result.items():
            if k != "总分":
                st.write(f"**{k}**：{v}/20")
                st.progress(v / 20)

    st.subheader("一、财务健康核心指标表")
    st.dataframe(build_core_indicator_table(answers), use_container_width=True, hide_index=True)
    st.info(get_core_indicator_conclusion(answers))

    st.subheader("二、五维因子评分表")
    st.dataframe(build_factor_score_table(score_result), use_container_width=True, hide_index=True)
    st.info(get_factor_conclusion(score_result))

    st.subheader("三、因子可视化分析")
    st.plotly_chart(build_factor_radar_chart(score_result), use_container_width=True)
    st.caption("提示：将鼠标移动到雷达图节点上，可查看该因子的详细解释。")
    st.plotly_chart(build_factor_bar_chart(score_result), use_container_width=True)
    st.caption("提示：柱状图适合快速对比各因子强弱，悬停可查看因子说明。")
    st.plotly_chart(build_target_line_chart(score_result), use_container_width=True)
    st.info("从提升路径来看，当前分值低于建议目标线的维度，通常就是后续优化的重点方向；若某些因子已接近或达到目标线，则说明这些方面已具备一定基础。")

    selected_factor = st.selectbox("选择一个因子查看详细解读", [k for k in score_result.keys() if k != "总分"])
    st.markdown(f"**{selected_factor} 详细解读：**")
    st.write(FACTOR_DETAIL_MAP[selected_factor])

    st.subheader("四、风险识别与优先级表")
    st.dataframe(build_risk_priority_table(answers), use_container_width=True, hide_index=True)
    st.info(get_risk_priority_conclusion())

    st.subheader("五、综合诊断摘要表")
    st.dataframe(build_summary_table(score_result), use_container_width=True, hide_index=True)
    st.info(get_summary_conclusion(score_result))

    st.subheader("六、风险提示")
    for item in report["风险提示"]:
        st.warning(item)

    st.subheader("七、参考建议")
    for idx, item in enumerate(report["建议"], start=1):
        st.success(f"{idx}. {item}")

    st.subheader("八、建议后续补充的信息")
    pending_items = []
    if answers.get("children") in ["有（学前/小学）", "有（中学/大学）"]:
        pending_items.append("子女教育目标金额、教育路径与计划准备年限")
    if answers.get("housing") in ["无房", "有房有贷款"]:
        pending_items.append("购房目标、首付储备、房贷月供或购房预算")
    if answers.get("retirement") != "已开始规划":
        pending_items.append("目标退休年龄、养老城市、期望退休后月支出")
    pending_items.append("总资产、总负债、月支出精确值")
    pending_items.append("保险配置情况（医保、重疾险、寿险等）")
    for item in pending_items:
        st.write(f"- {item}")

    st.divider()
    st.subheader("下一步")
    c1, c2 = st.columns(2)
    with c1:
        if st.button("不想体验了", use_container_width=True):
            st.session_state.page_mode = "done"
            st.rerun()
    with c2:
        if st.button("查看已形成的财富档案", use_container_width=True):
            st.session_state.page_mode = "archive"
            st.rerun()


if st.session_state.page_mode == "archive":
    answers = st.session_state.answers
    score_result = calculate_total_score(answers)
    report = generate_local_report(answers, score_result)

    st.subheader("📁 已形成的数据结果")
    st.caption("下面是基于当前问卷自动生成的财富档案与完整资产负债表。")

    tab1, tab2 = st.tabs(["财富档案（简版）", "资产负债表（完整估算版）"])

    with tab1:
        profile_df = build_simple_finance_profile_table(answers, report)
        st.dataframe(profile_df, use_container_width=True, hide_index=True)
        st.info("该档案为简版展示，只保留用户当前最关键的财务状态、风险等级与核心家庭责任，不展开过多细项。")

    with tab2:
        full_balance_df = allocate_assets_liabilities(answers)
        st.dataframe(full_balance_df, use_container_width=True, hide_index=True)
        st.info("该资产负债表为根据用户问卷选项自动估算生成，采用收入区间中位值作为基础，并与负债、现金流、房贷、教育、养老、投资等选项联动填入整张表。")

        total_assets = full_balance_df[full_balance_df["AFP家财分类"] == "资产"]["估算金额（元）"].sum()
        total_liabilities = full_balance_df[full_balance_df["AFP家财分类"] == "负债"]["估算金额（元）"].sum()
        net_assets = total_assets - total_liabilities

        c1, c2, c3 = st.columns(3)
        c1.metric("总资产（估算）", f"{total_assets:,.0f} 元")
        c2.metric("总负债（估算）", f"{total_liabilities:,.0f} 元")
        c3.metric("净资产（估算）", f"{net_assets:,.0f} 元")

    c1, c2 = st.columns(2)
    with c1:
        if st.button("返回报告页", use_container_width=True):
            st.session_state.page_mode = "report"
            st.rerun()
    with c2:
        if st.button("重新开始体验", use_container_width=True):
            st.session_state.answers = {}
            st.session_state.current_step = 0
            st.session_state.submitted = False
            st.session_state.page_mode = "survey"
            st.rerun()


if st.session_state.page_mode == "done":
    st.markdown("""
    <div class="card">
        <div class="card-title">本次体验已结束</div>
        <div>感谢你的体验，当前报告结果已经生成完成。</div>
        <div style="margin-top:10px;">如果之后你还想继续查看财富档案或资产负债表，可以随时重新进入。</div>
    </div>
    """, unsafe_allow_html=True)

    c1, c2 = st.columns(2)
    with c1:
        if st.button("重新开始", use_container_width=True):
            st.session_state.answers = {}
            st.session_state.current_step = 0
            st.session_state.submitted = False
            st.session_state.page_mode = "survey"
            st.rerun()
    with c2:
        if st.button("查看财富档案", use_container_width=True):
            st.session_state.page_mode = "archive"
            st.rerun()