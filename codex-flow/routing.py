"""Advisory task routing. Never return source text or weaken a frozen baseline."""
import re
import unicodedata


TOPICS = {
    "document": (r"文档|排版|格式|段落|文案|措辞|模板|汇报|报告|幻灯|标题|技术方案|标书|任务书|错别字|"
                 r"招标|投标|合同|页眉|页脚|分页|插图|润色|段文字|(?<![a-z])(?:word|docx?|pptx?|pdf|"
                 r"powerpoint|documents?|documentation|slides?|presentations?|proposals?|reports?|layout|markdown|"
                 r"formatting|paragraphs?|sentences?|headings?|titles?|templates?|wording|headers?|footers?|"
                 r"page breaks?|typos?|proofread|contracts?|tenders?|specifications?|specs?|brief)(?![a-z])"),
    "research": (r"论文|科研|学术|期刊|投稿|文献|引文|引用|综述|实验|研究|专利|参考资料|"
                 r"(?<![a-z])(?:research|academic|citations?|bibliograph(?:y|ies)|references?|papers?|thesis|"
                 r"journals?|manuscripts?|literature review|experiments?|patents?|doi)(?![a-z])"),
    "software": (r"软件|系统|项目开发|平台|页面|功能|前端|后端|前后端|联调|接口|函数|程序|模块|代码|构建|单测|"
                 r"脚本|数据库|开发|服务端|客户端|依赖|仓库|重构|部署|编译|迁移|回归测试|编程|网页|"
                 r"工作流|(?<![a-z])(?:code|apis?|sql|python|java|javascript|typescript|bugs?|git|ui|cli|apps?|"
                 r"(?<!patent )(?<!job )(?<!grant )applications?|web|tests?|testing|"
                 r"software|front[ -]?end|back[ -]?end|functions?|scripts?|databases?|modules?|features?|"
                 r"platforms?|systems?|repositories|repository|repos?|workflows?|comfyui|dependencies|dependency|"
                 r"endpoints?|services?|full[ -]?stack|refactor\w*|migrat\w*|deploy\w*)(?![a-z])"),
    "data": (r"数据(?!库)|报表|统计|表格|图表|可视化|清洗|数值|样本|工作簿|工作表|透视表|"
             r"(?<![a-z])(?:excel|xlsx?|csv|tsv|spreadsheets?|workbooks?|worksheets?|pivot tables?|charts?|"
             r"graphs?|datasets?|statistics|statistical|visuali[sz]ations?|samples?|data)(?![a-z])"),
}

GUIDANCE = {
    "light": "仅处理用户指定的小范围内容，核对改动，不扩大工作范围。",
    "standard": "聚焦本项产出，检查直接影响范围并记录验证结果。发现正式验收要求时升级。",
    "strict": "按 2.5 流程登记原件、独立提取、逐项追溯和独立终审，每阶段检查进度。",
    "engineering": "保留严格验收，拆分模块和依赖，分阶段联调、检查回归与集成风险。",
}

_BOUNDARY = r"(?:^|[，,。；;:：!！?\s]|然后|接下来)(?:请你?|please\s+)?(?:暂时|现在|目前|先)?"
# English auxiliary + verb questions frequently ask for an action. Match at
# clause boundaries so that "how to fix" and "the stop button" remain objects.
_CLAUSE = r"(?:^|[.,;:!?。\n]\s*|\b(?:then|but|and then)\s+)(?:please |kindly )?"
_ASK = r"(?:(?:can|could|will|would) you (?:please )?)?"
_VERB = (
    r"(?:add|build|create|develop|write|draft|prepare|edit|implement|fix|migrate|deploy|modify|"
    r"update|upgrade|integrate|refactor|change|replace|drop|remove|delete|relax|weaken|skip|revise|"
    r"publish|upload|share|collect|train|run|test|verify|generate|deliver|submit|export|translate|format|polish|"
    r"proofread|rephrase|adjust|rewrite|make|execute|complete|install|continue|resume|proceed)\b")
_EN_REQUEST = re.compile(_CLAUSE + _ASK + _VERB)
_EN_STOP = re.compile(
    _CLAUSE + _ASK + r"(?:"
    r"read[ -]?only\b|(?:pause|stop|hold on|hold off)\b(?! (?:button|feature|command|field|api))|"
    r"(?:only|just) (?:explain|report|inspect|review|read|check|analy[sz]e|discuss|answer|describe|"
    r"show|list|tell me|summari[sz]e|look at)\b|"
    r"(?:make )?no (?:file |code )?(?:changes?|edits?|modifications?|writes?)\b)|"
    r"\b(?:do not|must not|should not|never) (?:make (?:any )?(?:changes?|edits?)|change|modify|edit|"
    r"write|touch|alter|execute|continue|proceed|do anything)\b")
_EN_INFORMATION = re.compile(
    r"^(?:please |kindly )?" + _ASK +
    r"(?:what|how|why|when|where|who|which|whether|explain|tell me|describe|discuss|show me|"
    r"status|progress|show progress|give me (?:a |an )?(?:status|progress) update|"
    r"(?:review|check|assess|evaluate) (?:if|whether)|"
    r"(?:can|could|would|should|may) (?:we|i)|(?:does|did|is|are|has|have) (?:it|the|this|that|you))\b")
_EN_NEGATIVE = re.compile(
    _CLAUSE + r"(?:(?:(?:you|we|i|it) )?(?:do|will|should|can|must|would|could|may|shall) not |"
    r"never |no |avoid |refrain from )|"
    r"\bwithout (?:making (?:any )?changes|changing|modifying|editing|writing)\b|"
    r"\b(?:is|are) (?:prohibited|forbidden|banned|not (?:allowed|permitted))\b")


def normalized(text):
    """Use the same contractions for routing and direction signals."""
    value = unicodedata.normalize("NFKC", text).casefold().replace("’", "'")
    value = re.sub(r"[ \t]+", " ", value)
    value = re.sub(r"\b(?:can't|cannot)\b", "can not", value)
    value = re.sub(r"\bwon't\b", "will not", value)
    return re.sub(r"\b(do|does|did|could|would|should|must|is|are|was|were|has|have|had)n't\b", r"\1 not", value)


def english_request(text):
    """Distinguish direct requests from questions about a possible action."""
    return bool(_EN_REQUEST.search(text))


_STOP = (
    _BOUNDARY + r"(?:(?:暂停|停止|停下|停一停|停一下|到此为止|暂缓)(?!按钮|功能|接口|操作说明)|"
    r"只读(?!接口|权限|字段|模式切换)|(?:只|仅)(?:需要|需|要)?(?:查看|查阅|读|分析|回答|检查|汇报|解释|讨论)|"
    r"(?:不做|不干|别做)(?:了|下去|(?=[\s,。;.!?]|$)))|"
    r"(?:勿|别|不要|无需|禁止|暂不|先不|不做)(?:再|继续|做|进行|作)?(?:做任何|任何)?"
    r"(?:变更|改动|修改|改写|更改|改|动|写入|编辑|执行|操作|继续)(?:任何|项目中?的?|这些|我的)?"
    r"(?:文件|项目|代码|任务|操作|内容|工作|东西|了|下去|(?=[\s,。;.!?]|$))"
)
_QUESTION = (r"什么是|是什么|什么意思|有什么|有何|为什么|怎么|如何|区别|原理|是否|值不值得|有必要|"
             r"哪[个些里]|到哪一步|进展|进度|状态$|[吗呢么][?。! ]*$|[?]$|"
             r"^(?:请|帮我|给我)?(?:解释|说明一下|介绍|讲解|告诉我|说说|请问|回答)|"
             r"^(?:请)?(?:禁止|不要|不得|别|避免)(?:再|继续)?(?:训练|部署|联网|上传|执行|启动|生成|批量)")
_REQUEST = (r"帮我.{0,6}(?:写|改|做|生成|开发|实现|创建|升级|执行|完成|交付|修|部署|迁移|整理)|"
            r"(?:根据|按照|依照|按).{0,25}(?:核对|验证|编写|执行|提交|交付|实施|开发|完成|修正)|"
            + _BOUNDARY + r"(?:写|改|做(?!到哪)|更新|修复|润色|编写|开发|实现|生成|重构|迁移|部署|创建|"
            r"提交|交付|导出|制作|完成|测试|验证|[把将].{1,30}(?:改|写|做|换|升级))|"
            r"(?:并且?|然后|再|同时|接着)(?:请|帮我)?(?:改|写|修|开发|实现|制作|生成|部署|执行|完成|提交|更新|继续)")
_FORMAL = (r"正式.{0,8}(?:交付|报告|发布|文档|方案)|交付物|复杂交付|验收|需求书|任务书|标书|投标|招标|合同|"
           r"技术方案|论文|投稿|专利|文献综述|研究报告|最终版|多阶段|逐项|逐条|"
           r"\b(?:formal (?:delivery|report|document|release)|deliverables?|acceptance(?: criteria| tests?)?|"
           r"requirements? document|(?:task|project) brief|specifications?|specs?|statement of work|"
           r"technical proposal|manuscript|(?:academic |research )?paper|research report|literature review|thesis|"
           r"tenders?|contracts?|"
           r"patents?|final (?:version|draft)|multi[ -]stage|item by item|line by line)\b")
_ENGINEERING = (r"跨模块|跨仓库|多模块|多服务|前后端|前端.{0,25}后端|后端.{0,25}前端|"
                r"端到端|全栈|整[个套]系统|系统级|大型工程|全项目|全量重构|迁移|"
                r"(?:完整|从零|整套|开发|搭建|构建).{0,24}(?:平台|系统|应用|工程)|"
                r"\b(?:full[ -]?stack|cross[ -](?:module|repo(?:sitory)?)|multi[ -](?:module|service)|"
                r"(?:across|multiple) (?:the |several |multiple )?(?:modules|repositories|services)|"
                r"front[ -]?end.{0,40}back[ -]?end|back[ -]?end.{0,40}front[ -]?end|"
                r"end[ -]to[ -]end|system[ -](?:wide|level)|project[ -]wide|migrat\w*|"
                r"(?:build|implement|develop|create) (?:(?:a|an|the) )?"
                r"(?:(?!(?:for|to|of|from|on|with|and|in|about|the|a|an|patent|job|grant)\b)[a-z-]+ ){0,3}"
                r"(?:system|platform|application|app|software project)(?! (?:report|spec|proposal|document|plan)))\b")
_SMALL = (r"错别字|错字|标点|润色|改写|改名|缩短|标题调整|调整.{0,16}(?:标题|字号|图片|字体|位置)|"
          r"(?:改|编辑|修正).{0,8}(?:一句|一段|标题|措辞|格式)|"
          r"\b(?:typos?|punctuation|rephrase|proofread|polish|shorten|"
          r"(?:adjust|change|fix|edit|rewrite|update) (?:(?:a|the|this|one|single) ){0,2}"
          r"(?:sentence|paragraph|title|heading|wording|font|formatting))\b")


def classify(text, bound=False, task_metadata=False):
    """Return only coarse categories. An informational turn leaves ongoing work intact."""
    s = normalized(str(text or "")).strip()
    topics = [tag for tag, pattern in TOPICS.items() if re.search(pattern, s)] or ["general"]
    concept = re.search(r"^(?:[a-z0-9一-龥 ]{0,24})(?:是什么|什么意思|有何区别|进度如何|做到哪一步)[?。! ]*$", s)
    question = re.search(_QUESTION, s) or _EN_INFORMATION.search(s) or _EN_NEGATIVE.search(s)
    if not task_metadata and (not s or concept or re.search(_STOP, s) or _EN_STOP.search(s) or
                              (question and not (re.search(_REQUEST, s) or english_request(s)))):
        return dict(level="light", topics=topics, reasons=["问答、进度或只读要求"],
                    guidance="本轮只回答或依要求暂停，不变更交付物，不取消原任务的验收要求。", readonly=True)
    # Writing about a migration and carrying it out involve different risks.
    planning = (re.search(r"迁移方案|迁移计划|迁移报告|迁移文档|技术方案|"
                          r"\bmigration (?:plan|report|document|proposal)\b|\btechnical proposal\b", s)
                and not re.search(r"(?:开发|实现|实施|执行|完成|开展).{0,12}(?:迁移|联调|开发|重构|改造)|"
                                  r"\b(?:execute|perform|run|implement|complete|carry out) (?:the |a |an )?"
                                  r"(?:[a-z-]+ ){0,2}migration\b|"
                                  r"\bmigrate\b", s))
    integration = (re.search(r"跨项目|换个项目|多个项目|跨会话|\b(?:cross[ -]|across |multiple )(?:projects?|sessions?)\b", s)
                   and re.search(r"升级|加入|实现|集成|联调|\b(?:upgrade|implement|integrate|integration)\b", s))
    if (integration or re.search(_ENGINEERING, s)) and not planning:
        level, reason = "engineering", "跨模块、迁移或系统工程"
    elif bound or planning or re.search(_FORMAL, s):
        level, reason = "strict", "已关联验收任务" if bound else "正式交付、规格或验收"
    elif re.search(_SMALL, s):
        level, reason = "light", "局部文字或格式调整"
    else:
        level, reason = "standard", "一般单项工作"
    return dict(level=level, topics=topics, reasons=[reason], guidance=GUIDANCE[level], readonly=False)
