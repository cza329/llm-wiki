---
type: methodology
title: Facebook B2B 线索表单标准化作业流程
created: 2026-07-07
updated: 2026-07-07
tags: [facebook, b2b, sop, lead-generation]
related: [facebook-b2b-ad-launch-sop, facebook-instant-form-setup, facebook-b2b-three-dimensional-locking, b2b-lead-generation]
sources: ["7615185628859459825_原文.md"]
---

# Facebook B2B 线索表单标准化作业流程

本 SOP 旨在规范 Facebook B2B 广告中“即时表单 (Instant Forms)"的搭建与配置标准，确保在获取线索的同时，最大化地过滤 C 端无效流量并建立品牌信任。此流程应作为 [Facebook B2B 广告搭建 SOP](/wiki/methodology/facebook-b2b-ad-launch-sop.md) 中“转化位置设置”环节的执行细则。

## 阶段一：入口与权限配置

1.  **进入管理后台**：登录 [Facebook 广告管理工具](/wiki/entity/facebook-ads-manager.md)，点击左上角菜单 > “所有工具” > “即时表单”。
2.  **创建新表单**：点击右上角绿色按钮“创建表单”。
3.  **基础命名**：在“表单名称”栏输入具有辨识度的名称（例：`B2B_产品名_日期`）。
4.  **关键设置（必做）**：
    - 点击右上角 **“设置 (Settings)"** 标签页。
    - 找到 **“表单分享 (Form Sharing)"** 选项。
    - **动作**：必须将其更改为 **“开放 (Open)"**。
    - *警示*：若不执行此步，表单将无法对公众可见，导致广告无法跑量。

## 阶段二：信任背书与内容填充

1.  **编辑简介 (Intro)**：
    - 点击左侧菜单“简介”。
    - **填写要素**：
        - **资历**：工厂/公司成立年限（例：Established in 2010）。
        - **主业**：核心产品名称及优势（例：Specializing in CNC Machining Parts）。
        - **位置**：工厂具体所在地（例：Located in Shenzhen, China）。
    - *目的*：在无独立站跳转的情况下，利用此板块展示硬实力，消除用户疑虑。
2.  **隐私政策链接**：
    - 点击“隐私政策 (Privacy Policy)"链接输入框。
    - **优先方案**：填入独立站或公司官网的隐私政策页面 URL。
    - **备选方案**：若无网站，**填入 Facebook 公共主页 (Page) 的 URL**。系统认可此链接作为合规凭证。

## 阶段三：B/C 端筛选机制设计

1.  **添加问题 (Add Questions)**：
    - 点击“添加问题”按钮。
    - **题型选择**：推荐使用 **“单选题 (Multiple Choice)"**。
2.  **设置身份验证题**：
    - **问题文本**：输入 "Are you an individual buyer or a company purchaser?"（您是个体买家还是公司采购？）。
    - **选项设置**：
        - 选项 A: Individual Buyer (个体买家)
        - 选项 B: Company Purchaser (公司采购)
    - *进阶策略*：若需更严格筛选，可设置条件逻辑，选择“个体买家”后直接显示“抱歉我们仅服务企业客户”并结束表单；选择“公司采购”则继续填写联系方式。
3.  **联系信息收集**：
    - 添加标准问题：选择“电话号码 (Phone Number)"或“电子邮件 (Email)"。建议至少收集一项以便跟进。

## 阶段四：转化闭环与发布

1.  **完成页设置 (Completion Screen)**：
    - 点击左侧菜单“完成页”。
    - **标题与描述**：撰写感谢语及下一步指引（例："Thanks! Our engineer will contact you shortly."）。
    - **行动号召 (CTA)**：
        - 按钮类型选择：**“呼叫商家 (Call Business)"**。
        - 电话号码：填入公司用于接收询盘的业务手机号或固话。
    - *目的*：利用用户提交后的黄金时间，促成即时电话沟通。
2.  **发布表单**：
    - 检查所有设置无误后，点击右上角 **“发布 (Publish)"**。
    - 记录生成的表单 ID 或名称，以便在广告组层级调用。

## 阶段五：广告组关联与测试

1.  **广告组设置**：
    - 在创建广告系列时，营销目标必须选择 **“潜在客户 (Leads)"**。
    - 转化位置选择 **“即时表单 (Instant Forms)"**。
    - 在“表单”下拉菜单中，选择刚才创建的表单。
2.  **定向配合**：
    - 务必配合 [B2B 三维锁定策略](/wiki/concept/facebook-b2b-three-dimensional-locking.md) 进行受众定向，不要依赖表单单独完成所有筛选工作。
3.  **前端测试**：
    - 广告上线前，务必使用预览工具或真实账号测试表单流程，确保“开放分享”生效，且隐私链接可跳转。

## 注意事项

- **数据同步**：表单收集的线索需定期下载或通过 API 同步至 CRM，避免积压。
- **响应速度**：结合 [询盘即时响应机制](/wiki/concept/lead-response-automation.md)，确保在用户提交表单后 1 小时内（最好是 10 分钟内）取得联系，转化率最高。
- **合规风险**：虽然可用公共主页链接代替隐私政策，但若业务涉及欧盟等严格地区，建议尽快搭建简易独立站以符合 GDPR 等法规要求。