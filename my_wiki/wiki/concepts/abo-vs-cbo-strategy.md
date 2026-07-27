---
type: concept
title: ABO 与 CBO 预算策略分工
created: 2026-07-07
updated: 2026-07-07
tags: [facebook, budget, optimization, strategy]
related: [facebook-ad-three-tier-structure, budget-efficiency-optimization, facebook-material-first-testing-sop]
sources: ["7651624657951815281_原文.md"]
---

# ABO 与 CBO 预算策略分工

**ABO (Ad Set Budget Optimization)** 与 **CBO (Campaign Budget Optimization)** 是 [Facebook 广告管理工具](/wiki/concept/[Facebook 广告管理工具](/wiki/concept/Facebook 广告管理工具.md).md)中两种核心的预算控制模式。二者并非简单的优劣之分，而是分别对应广告投放生命周期的不同阶段：**ABO 主导测试与控制，CBO 主导放量与效率**。

## 1. ABO：测试阶段的控制利器

- **定义**：广告组预算优化。广告主在每个广告组层级手动设定具体的日预算或终身预算。
- **核心机制**：**强制分配**。无论算法认为哪个广告组表现更好，它都必须严格遵守广告主设定的预算上限进行投放。
- **适用场景**：
    - **冷启动测试**：在需要公平对比不同变量（如多条素材或多个受众）时，ABO 能防止算法过早地将预算全部倾斜给某一个单元，确保每个测试对象都能获得足够的曝光数据（Impressions）以证明其潜力。
    - **特定人群保护**：当某些高价值但竞争激烈的受众需要保证最低曝光量时，ABO 是唯一选择。
- **优势**：数据归因清晰，变量控制严格，适合执行 [单一变量原则 (广告投放)|单一变量原则](/wiki/concept/single-variable-principle-in-ads.md)。
- **劣势**：管理成本高，无法利用算法在广告组间自动调优预算，可能导致部分预算浪费在表现较差的组上。

## 2. CBO：放量阶段的效率引擎

- **定义**：广告系列预算优化。广告主仅在广告系列层级设定总预算，由系统算法自动在各广告组间动态分配。
- **核心机制**：**动态择优**。算法会实时监测各广告组的表现，将大部分预算自动分配给转化率最高、成本最低的“赢家”广告组，而减少或停止对表现差的小组的投放。
- **适用场景**：
    - **规模化放量**：当素材和人群均已验证成功，目标是最大化转化数量或 ROAS 时。
    - **成熟账户维护**：减少人工微调预算的工作量，依赖算法应对实时竞价波动。
- **优势**：资金利用效率极高，能快速捕捉实时表现最好的机会，降低整体 CPA。
- **劣势**：在测试期容易导致“马太效应”，新加入的测试素材或人群可能因初期数据少而无法获得预算，导致测试失败。

## 3. 生命周期应用策略

根据 [Facebook 素材优先测试法 SOP](/wiki/methodology/facebook-material-first-testing-sop.md)，二者的切换时机如下：

| 阶段 | 目标 | 推荐模式 | 理由 |
| :--- | :--- | :--- | :--- |
| **测素材** | 筛选高 CTR/低 CPC 内容 | **ABO** | 确保每条素材都有公平曝光，避免算法因随机性埋没好素材。 |
| **测人群** | 锁定高转化兴趣词 | **ABO** | 强制预算平分给不同兴趣组，准确对比哪类人群更买单。 |
| **放量** | 扩大规模，降低 CPA | **CBO** | 让算法自动将预算集中到已验证的“素材 + 人群”组合，实现效率最大化。 |

## 4. 常见误区

- **新手直接上 CBO**：在未有赢家素材前使用 CBO，往往导致预算被某一条随机素材迅速跑偏，其他测试素材毫无曝光，无法完成有效筛选。
- **测试期频繁切换**：在 ABO 测试尚未跑出统计显著性数据时，过早切换至 CBO 会打断算法学习，导致数据混乱。

## 关联概念

- [Facebook 广告三层级架构](/wiki/concept/facebook-ad-three-tier-structure.md)
- [预算效率优化](/wiki/concept/budget-efficiency-optimization.md)
- [单一变量原则](/wiki/concept/single-variable-principle-in-ads.md)