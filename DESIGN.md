# Design System — 数据底座

## Source Of Truth

本项目的唯一设计系统来源不是这份文件本身，而是目录：

- 官方规范页：`https://ant.design/docs/spec/introduce-cn/`
- `docs/5前端设计/Ant Design System/README.md`
- `docs/5前端设计/Ant Design System/colors_and_type.css`
- `docs/5前端设计/Ant Design System/preview/`

这份 `DESIGN.md` 的职责是把仓库级规则讲清楚，让页面实现、设计审查和后续开发都能先读一个入口文件，再回到上述目录取细节。

如果本文件、本地 `Ant Design System` 目录和官方规范有冲突，优先级如下：

1. 官方规范页 `https://ant.design/docs/spec/introduce-cn/`
2. `docs/5前端设计/Ant Design System/`
3. 本文件

## Product Context

- **What this is:** 一个面向 SPIC 江苏能源数据底座的一阶段本地验证与只读原型仓库
- **Who it's for:** 内部实施、数据治理、主数据梳理、测点质量与指标加工相关人员
- **Project type:** 企业级内部 Web 应用，不是营销站，不是品牌官网
- **Current UI focus:** `front-end/` 下的主数据只读说明页，采用 Ant Design / Ant Design Pro 的企业后台语言

## Aesthetic Direction

- **Direction:** Ant Design enterprise app UI
- **Mood:** 专业、克制、明确、可扫描。用户进入页面后应快速定位对象、理解结构、执行只读核查。
- **Decoration level:** minimal
- **Reference system:** Ant Design + Ant Design Pro

官方规范里的四个设计价值观，视为本仓库 UI 取舍时的上位原则：

- **自然**：减少认知摩擦，让用户按直觉完成任务
- **确定性**：页面层级、状态、操作都要明确，不靠猜
- **意义感**：所有信息都服务实际业务目标，不做装饰性内容堆叠
- **生长性**：结构要能扩展到更多主数据、测点、质量检核和指标页面

本项目不追求品牌化视觉噱头。它的设计目标不是“惊艳”，而是“可信、清晰、稳定”。

对这个项目来说，最重要的不是“像 Ant Design”，而是符合 Ant Design 官方对企业级产品的判断：复杂场景下仍然要高复用、高确定性、可快速响应。

## Typography

- **Primary stack:** `-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, 'Noto Sans', sans-serif`
- **Code/data stack:** `'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, Courier, monospace`
- **Base size:** `14px`
- **Scale:** `12 / 14 / 16 / 20 / 24 / 30 / 38px`
- **Weights:** `400` 为正文，`600` 为标题和强调
- **Usage rule:** 不引入额外品牌字体，不做展示型字体实验，不做营销页大字报式排版

对这个仓库来说，字体不是表达个性的地方。可读性和系统一致性才是。

## Color

- **Primary:** `#1677ff`
- **Success:** `#52c41a`
- **Warning:** `#faad14`
- **Error:** `#ff4d4f`
- **Info:** `#1677ff`
- **Text primary:** `rgba(0, 0, 0, 0.88)`
- **Text secondary:** `rgba(0, 0, 0, 0.65)`
- **Text tertiary:** `rgba(0, 0, 0, 0.45)`
- **Layout background:** `#f5f5f5`
- **Container background:** `#ffffff`
- **Border secondary:** `#f0f0f0`

规则：

- 主色只用于激活态、主操作、关键链接和焦点
- 状态色只表达状态，不承担装饰任务
- 不使用紫色渐变、蓝紫混合品牌背景、装饰性高饱和大面积铺底
- 深色模式不是当前原型范围，后续如果启用，仍然遵循 Ant Design Dark Token

## Spacing

- **Base unit:** `4px`
- **Core scale:** `4 / 8 / 12 / 16 / 20 / 24 / 32 / 40 / 48 / 64px`
- **Control heights:** `24 / 32 / 40px`
- **Project preference:** 页面层使用 `16px` 和 `24px` 为主，局部控件间距收在 `8px` 和 `12px`

对于这个项目，空间感的关键词不是宽松，而是有秩序。

## Radius, Border, Elevation

- **Radius XS:** `2px`
- **Radius SM:** `4px`
- **Radius Base:** `6px`
- **Radius LG:** `8px`
- **Border:** `1px solid #f0f0f0`
- **Shadow policy:** 优先边框和层级，不主动堆阴影

项目内规则：

- 卡片默认使用 `8px` 圆角
- 常规内容卡可以只保留浅边框，不必强上 Ant 默认阴影
- 抽屉、浮层、菜单可沿用 Ant 默认层级
- 禁止彩色左边框卡片、厚重投影卡片、过度圆润的“气泡 UI”

## Layout

- **Approach:** grid-disciplined
- **App header:** 使用 Ant Design Pro 风格的 `56px` 顶部全局头部
- **Page structure:** 页头说明 + 左侧对象目录 + 右侧主工作区 + 右侧抽屉
- **Desktop content pattern:** `320px` 左侧导航列 + 自适应内容列
- **Max content behavior:** 内容区保持企业后台宽屏布局，不做营销页式超大留白

当前主数据页的实现应继续遵守这些结构规则：

- 左侧目录负责切换对象类型
- 右侧主工作区承担详情、字段表、关系规则
- 深一层信息通过右侧抽屉进入
- 不做卡片宫格首页，不做多层级浮夸导航，不做中心对齐营销布局

## Motion

- **Approach:** minimal-functional
- **Durations:** `0.1s / 0.2s / 0.3s`
- **Easing:** 沿用 Ant Design token 默认 easing
- **Usage:** 仅用于 hover、focus、drawer、tabs、segmented、menu 选中切换等必要反馈

不做滚动编排、装饰性视差、夸张位移动效。

## Component Expectations

- 顶部导航：`Menu` 水平导航，`主数据` 为激活态，其余可见但禁用
- 目录导航：`Card + Input.Search + Menu + Affix`
- 内容主体：`PageContainer + Card + Descriptions + Table + Tabs`
- 深层解释：`Drawer + Descriptions + Alert`
- 状态表达：`Tag / Badge / Alert`，不用自制状态组件

## Copy Rules

- 中文优先，英文只在技术字段、代码、表名、`entity_type` 等必须场景出现
- 标签要短，句子要短
- 不写口号，不写产品宣传语
- 页面文案应解释对象、来源、规则、影响，不解释“这个系统多厉害”

## Anti-Patterns

以下模式在本仓库中视为设计偏航：

- 紫色或蓝紫渐变作为主视觉
- 三列功能卡片宫格作为默认页面骨架
- 图标套彩色圆底，重复铺满页面
- 所有内容居中排版
- 所有组件统一大圆角
- 毛玻璃、光晕、装饰性 blob、波浪分割线
- 营销页式 Hero、夸张主标题、品牌型口号
- 为了“看起来高级”引入和 Ant Design 冲突的字体与配色

## Preview Assets

设计系统已有预览文件，可直接打开核对：

- `docs/5前端设计/Ant Design System/preview/colors-brand.html`
- `docs/5前端设计/Ant Design System/preview/colors-neutral.html`
- `docs/5前端设计/Ant Design System/preview/colors-semantic.html`
- `docs/5前端设计/Ant Design System/preview/type-scale.html`
- `docs/5前端设计/Ant Design System/preview/components-buttons.html`
- `docs/5前端设计/Ant Design System/preview/components-menus.html`
- `docs/5前端设计/Ant Design System/preview/components-cards.html`

## Implementation Rule

在这个仓库里，任何视觉或 UI 决策都应遵守下面顺序：

1. 先看 `DESIGN.md`
2. 再看 `docs/5前端设计/Ant Design System/README.md`
3. 需要 token 细节时看 `colors_and_type.css`
4. 需要组件观感时看 `preview/` 下的 HTML 预览

如果设计审查、页面实现、文档方案三者不一致，优先把实现和文档拉回这一套设计系统，而不是继续发明新样式。

## Decisions Log

| Date | Decision | Rationale |
|------|----------|-----------|
| 2026-04-21 | 认定 `docs/5前端设计/Ant Design System/` 为仓库唯一设计系统来源 | 仓库已具备完整 Ant Design 设计资产，没必要再平行维护第二套系统 |
| 2026-04-21 | 在 repo 根新增 `DESIGN.md` 作为设计入口文件 | 让后续页面实现、设计审查、文档同步先读一个统一入口 |
| 2026-04-21 | 将官方规范页 `https://ant.design/docs/spec/introduce-cn/` 提升为最高优先级参考 | 后续设计判断不能只停留在 token 和组件层，还要遵循官方设计价值观 |
