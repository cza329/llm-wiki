---
type: concept
title: 公私域行为隔离
created: 2026-07-07
updated: 2026-07-07
tags: [facebook, risk-management, compliance, strategy]
related: [facebook-page, page-security-hardening, facebook-b2b-ad-launch-sop]
sources: ["7637060127807669882_原文.md"]
---

# 公私域行为隔离

**公私域行为隔离 (Public-Private Behavior Segregation)** 是 Facebook 生态中一项核心的风控规避原则，指严格区分 **私人社交行为**（在[个人号](/wiki/concept/facebook-page.md)上进行）与 **商业营销行为**（在公共主页上进行），避免在私人账号上执行高频、规模化的商业操作。

## 核心逻辑

Facebook 平台算法基于账号属性判定风险等级：
*   **个人号 (Personal Profile)**：定义为私人社交空间。其正常行为模式是与熟人互动、分享生活。若在此载体上执行**大量加陌生人**、**频繁私信导流**、**长期直接投放商业广告**等行为，会被系统判定为滥用私人社交功能进行商业营销，极易触发风控机制，导致限流或封号。
*   **公共主页 (Facebook Page)**：定义为商业实体展示空间。其设计初衷即为承载品牌推广、广告投放和客户互动。在此载体上执行上述商业行为符合平台预期，风险极低。

## 常见误区与后果

许多 B2B 外贸从业者误以为封号是因为“广告内容违规”，实则是因为**载体选择错误**。
*   **误区**：为了省事或利用个人号的某些功能（如加好友），直接在个人号上跑广告或引流。
*   **后果**：即使广告素材完全合规，账号仍会因“行为性质与载体属性不符”而被系统标记为高风险，最终导致“无违规却封号”的悲剧。

## 实施策略

1.  **载体剥离**：将所有商业广告投放、客户引流、品牌宣传行为完全迁移至 **[Facebook 公共主页](/wiki/entity/facebook-page.md)**。
2.  **个人号净化**：个人号仅用于正常的私人社交互动，避免大规模添加陌生好友或发送营销私信。
3.  **资产绑定**：确保广告账户绑定的落地页和发件人均为公共主页，而非个人身份。

## 关联概念

*   [公共主页安全加固](/wiki/concept/page-security-hardening.md)：在确立公共主页为载体后，需进一步通过权限设置等手段加固其安全性。
*   [Facebook B2B 广告搭建 SOP](/wiki/methodology/facebook-b2b-ad-launch-sop.md)：在该 SOP 的准备阶段，必须包含“载体合规性检查”，确认已实现公私域行为隔离。