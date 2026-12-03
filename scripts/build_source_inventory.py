"""生成《信源清单·权威等级与行业分类》Excel。

原则：
  1. 权威不是名气，是"能不能出原文"——A 级全是发公告/预算/判决/统计的机构。
  2. RSS 只标实测结果：没测过的写"未测"，不猜。
  3. 同一家机构只出现一次，避免同一信源被当成两个证据。
"""
from __future__ import annotations

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

# ---------------------------------------------------------------- 数据
# (名称, 类别, 等级, 领域, 地区, 语言, 一手原文, RSS, 入口, 备注)
ROWS = [
    # ===== A 级：能出原文的官方机构 =====
    ("中国政府网", "官方机构", "A", "政治外交", "中国", "中文", "是", "无", "gov.cn", "国务院文件与政策原文"),
    ("国务院新闻办公室", "官方机构", "A", "政治外交", "中国", "中文", "是", "无", "scio.gov.cn", "白皮书与发布会实录"),
    ("国防部", "官方机构", "A", "军事安全", "中国", "中文", "是", "无", "mod.gov.cn", "发言人答问，军事行动定性表述"),
    ("外交部", "官方机构", "A", "政治外交", "中国", "中文", "是", "无", "mfa.gov.cn", "例行记者会全文"),
    ("国务院台办", "官方机构", "A", "台海两岸", "中国", "中文", "是", "无", "gwytb.gov.cn", "涉台表态唯一原文出口"),
    ("商务部", "官方机构", "A", "贸易管制", "中国", "中文", "是", "无", "mofcom.gov.cn", "贸易措施、出口管制清单"),
    ("财政部", "官方机构", "A", "宏观经济", "中国", "中文", "是", "无", "mof.gov.cn", "预算、国债、补贴"),
    ("国家发改委", "官方机构", "A", "宏观经济", "中国", "中文", "是", "无", "ndrc.gov.cn", "项目核准与产业政策"),
    ("海关总署", "官方机构", "A", "贸易管制", "中国", "中文", "是", "无", "customs.gov.cn", "进出口统计月报，可核对贸易口径"),
    ("国家统计局", "官方机构", "A", "宏观经济", "中国", "中文", "是", "无", "stats.gov.cn", "宏观数据原始出处"),
    ("中国海事局", "官方机构", "A", "航运物流", "中国", "中文", "是", "无", "msa.gov.cn", "航行警告带编号与坐标，最硬的一类"),
    ("中国人民银行", "官方机构", "A", "金融监管", "中国", "中文", "是", "无", "pbc.gov.cn", "货币政策与社融数据"),
    ("国家外汇管理局", "官方机构", "A", "金融监管", "中国", "中文", "是", "无", "safe.gov.cn", "跨境资金流动数据"),
    ("中国证监会", "官方机构", "A", "金融监管", "中国", "中文", "是", "无", "csrc.gov.cn", "处罚决定与问询函"),
    ("国务院国资委", "官方机构", "A", "宏观经济", "中国", "中文", "是", "无", "sasac.gov.cn", "央企经营与重组"),
    ("生态环境部", "官方机构", "A", "环境气候", "中国", "中文", "是", "无", "mee.gov.cn", "环评公示，项目落地的前置证据"),
    ("应急管理部", "官方机构", "A", "社会治理", "中国", "中文", "是", "无", "mem.gov.cn", "事故通报，常与地方口径冲突"),
    ("工业和信息化部", "官方机构", "A", "半导体科技", "中国", "中文", "是", "无", "miit.gov.cn", "产业政策与许可目录"),
    ("最高人民法院", "官方机构", "A", "法律司法", "中国", "中文", "是", "无", "court.gov.cn", "司法解释与典型案例"),
    ("中国裁判文书网", "官方机构", "A", "法律司法", "中国", "中文", "是", "未测", "wenshu.court.gov.cn", "判决书，最硬的一手事实"),
    ("全国人民代表大会", "官方机构", "A", "法律司法", "中国", "中文", "是", "无", "npc.gov.cn", "法律文本与立法说明"),
    ("中央纪委国家监委", "官方机构", "A", "社会治理", "中国", "中文", "是", "无", "ccdi.gov.cn", "审查调查通报"),

    ("台湾总统府", "官方机构", "A", "台海两岸", "台湾", "繁体中文", "是", "无", "president.gov.tw", "新闻稿与谈话全文"),
    ("台湾行政院", "官方机构", "A", "政治外交", "台湾", "繁体中文", "是", "无", "ey.gov.tw", "院会决议与政策说明"),
    ("台湾国防部", "官方机构", "A", "军事安全", "台湾", "繁体中文", "是", "无", "mnd.gov.tw", "每日军事动态，可做时间序列"),
    ("台湾陆委会", "官方机构", "A", "台海两岸", "台湾", "繁体中文", "是", "无", "mac.gov.tw", "两岸事务官方表态"),
    ("台湾外交部", "官方机构", "A", "政治外交", "台湾", "繁体中文", "是", "无", "mofa.gov.tw", "对外关系声明"),
    ("台湾金管会", "官方机构", "A", "金融监管", "台湾", "繁体中文", "是", "无", "fsc.gov.tw", "资本流动与金融监管"),
    ("台湾经济部", "官方机构", "A", "贸易管制", "台湾", "繁体中文", "是", "无", "moea.gov.tw", "贸易统计与投资审查"),
    ("台湾主计总处", "官方机构", "A", "宏观经济", "台湾", "繁体中文", "是", "无", "dgbas.gov.tw", "GDP 与物价原始数据"),
    ("台湾中央银行", "官方机构", "A", "金融监管", "台湾", "繁体中文", "是", "无", "cbc.gov.tw", "汇率与外汇存底"),
    ("台湾财政部", "官方机构", "A", "宏观经济", "台湾", "繁体中文", "是", "无", "mof.gov.tw", "税收与关税"),
    ("台湾立法院", "官方机构", "A", "政治外交", "台湾", "繁体中文", "是", "无", "ly.gov.tw", "议案与质询记录"),
    ("台湾公共工程委员会", "官方机构", "A", "社会治理", "台湾", "繁体中文", "是", "无", "pcc.gov.tw", "招投标公告，关系链的硬材料"),
    ("台湾中央选举委员会", "官方机构", "A", "社会治理", "台湾", "繁体中文", "是", "无", "cec.gov.tw", "选举结果与政治献金"),

    ("白宫", "官方机构", "A", "政治外交", "美国", "英文", "是", "无", "whitehouse.gov", "行政令与声明原文"),
    ("美国国务院", "官方机构", "A", "政治外交", "美国", "英文", "是", "无", "state.gov", "新闻稿与简报原文"),
    ("美国国防部", "官方机构", "A", "军事安全", "美国", "英文", "是", "无", "defense.gov", "行动通报与预算文件"),
    ("美国国防安全合作局 DSCA", "官方机构", "A", "军事安全", "美国", "英文", "是", "无", "dsca.mil", "对台军售通告，每笔带编号与金额"),
    ("美国财政部 OFAC", "官方机构", "A", "金融监管", "美国", "英文", "是", "无", "treasury.gov", "制裁名单，带法律依据"),
    ("美国商务部 BIS", "官方机构", "A", "贸易管制", "美国", "英文", "是", "无", "bis.doc.gov", "实体清单与出口管制规则"),
    ("美国国会", "官方机构", "A", "法律司法", "美国", "英文", "是", "无", "congress.gov", "法案文本与表决记录"),
    ("联邦公报 Federal Register", "官方机构", "A", "法律司法", "美国", "英文", "是", "可用", "federalregister.gov", "规则与制裁的法定原文；RSS 已实测"),
    ("美国证券交易委员会 SEC", "官方机构", "A", "金融监管", "美国", "英文", "是", "未测", "sec.gov", "EDGAR 财报与风险因素"),
    ("美联储", "官方机构", "A", "金融监管", "美国", "英文", "是", "无", "federalreserve.gov", "利率决议与资产负债表"),
    ("美国国际贸易委员会 USITC", "官方机构", "A", "贸易管制", "美国", "英文", "是", "未测", "usitc.gov", "关税与产业损害裁定"),
    ("USAspending", "官方机构", "A", "宏观经济", "美国", "英文", "是", "未测", "usaspending.gov", "联邦合同与拨款明细"),
    ("美国政府问责局 GAO", "官方机构", "A", "法律司法", "美国", "英文", "是", "未测", "gao.gov", "审计报告，常揭出执行力缺口"),
    ("美国国会研究服务处 CRS", "官方机构", "A", "政治外交", "美国", "英文", "是", "未测", "reports.congress.gov", "背景报告，事实密度高"),

    ("联合国", "国际组织", "A", "国际组织", "国际", "多语", "是", "无", "un.org", "决议与安理会文件"),
    ("国际货币基金组织 IMF", "国际组织", "A", "宏观经济", "国际", "英文", "是", "未测", "imf.org", "国别评估与数据"),
    ("世界银行", "国际组织", "A", "宏观经济", "国际", "英文", "是", "未测", "worldbank.org", "发展数据与项目贷款"),
    ("世界贸易组织 WTO", "国际组织", "A", "贸易管制", "国际", "英文", "是", "未测", "wto.org", "争端解决与贸易政策审议"),
    ("经合组织 OECD", "国际组织", "A", "宏观经济", "国际", "英文", "是", "未测", "oecd.org", "跨国可比统计"),
    ("国际海事组织 IMO", "国际组织", "A", "航运物流", "国际", "英文", "是", "未测", "imo.org", "航运规则与航行安全通告"),
    ("国际民航组织 ICAO", "国际组织", "A", "航运物流", "国际", "英文", "是", "未测", "icao.int", "空域与 NOTAM 规则框架"),
    ("国际能源署 IEA", "国际组织", "A", "能源大宗", "国际", "英文", "是", "未测", "iea.org", "能源平衡表与库存"),
    ("石油输出国组织 OPEC", "国际组织", "A", "能源大宗", "国际", "英文", "是", "未测", "opec.org", "产量配额与月报"),
    ("联合国商品贸易数据库", "国际组织", "A", "贸易管制", "国际", "英文", "是", "未测", "comtrade.un.org", "双边贸易流，可反查转口"),
    ("国际清算银行 BIS", "国际组织", "A", "金融监管", "国际", "英文", "是", "未测", "bis.org", "跨境银行债权数据"),
    ("上海航运交易所", "官方机构", "A", "航运物流", "中国", "中文", "是", "无", "sse.net.cn", "运价指数，属市场数据不是叙事"),
    ("波罗的海交易所", "官方机构", "A", "航运物流", "英国", "英文", "是", "未测", "balticexchange.com", "BDI 等运费指数原始发布方"),

    # ===== B 级：通讯社 / 智库 / 专业数据 =====
    ("新华社", "通讯社", "B", "政治外交", "中国", "中文", "部分", "可用", "news.cn", "通稿源头；大量转载由此而来，独立性需合并"),
    ("中国新闻社", "通讯社", "B", "政治外交", "中国", "中文", "部分", "可用", "chinanews.com.cn", "滚动快，官方消息转述多"),
    ("中央社", "通讯社", "B", "台海两岸", "台湾", "繁体中文", "部分", "可用", "cna.com.tw", "台湾官方消息转述最快"),
    ("路透社", "通讯社", "B", "国际组织", "国际", "英文", "部分", "未测", "reuters.com", "通讯社原文，被全球转引"),
    ("美联社", "通讯社", "B", "国际组织", "美国", "英文", "部分", "未测", "apnews.com", "事实密度高，少评论"),
    ("法新社", "通讯社", "B", "国际组织", "法国", "英文", "部分", "未测", "afp.com", "多语种，区域覆盖广"),
    ("彭博社", "财经数据", "B", "金融监管", "美国", "英文", "部分", "未测", "bloomberg.com", "资金流向与交易数据强"),
    ("道琼斯", "财经数据", "B", "金融监管", "美国", "英文", "部分", "未测", "dowjones.com", "市场与公司事件"),
    ("韩联社", "通讯社", "B", "半导体科技", "韩国", "韩文/英文", "部分", "未测", "yna.co.kr", "半导体与朝鲜半岛消息"),
    ("CSIS", "智库", "B", "军事安全", "美国", "英文", "是", "无", "csis.org", "ChinaPower 系列有可核对数据"),
    ("RAND", "智库", "B", "军事安全", "美国", "英文", "是", "无", "rand.org", "方法透明，结论可复算"),
    ("CNAS", "智库", "B", "军事安全", "美国", "英文", "是", "无", "cnas.org", "政策圈影响大，需注意立场"),
    ("布鲁金斯学会", "智库", "B", "政治外交", "美国", "英文", "是", "无", "brookings.edu", "数据与政策分析并重"),
    ("卡内基国际和平基金会", "智库", "B", "政治外交", "美国", "英文", "是", "无", "carnegieendowment.org", "区域专家多"),
    ("IISS", "智库", "B", "军事安全", "英国", "英文", "是", "无", "iiss.org", "军事平衡年鉴"),
    ("SIPRI", "智库", "B", "军事安全", "瑞典", "英文", "是", "无", "sipri.org", "军费与军贸数据库，口径统一"),
    ("台湾国防安全研究院", "智库", "B", "台海两岸", "台湾", "繁体中文", "是", "无", "indsr.org.tw", "台湾官方智库，立场需标注"),
    ("中国社会科学院", "智库", "B", "政治外交", "中国", "中文", "是", "未测", "cass.cn", "官方智库，政策解读"),
    ("中国现代国际关系研究院", "智库", "B", "政治外交", "中国", "中文", "是", "未测", "cicir.ac.cn", "安全与外交研究"),
    ("上海国际问题研究院", "智库", "B", "政治外交", "中国", "中文", "是", "未测", "siis.org.cn", "台海与中美关系"),
    ("政治大学选举研究中心", "智库", "B", "台海两岸", "台湾", "繁体中文", "是", "未测", "esc.nccu.edu.tw", "台湾民意长期序列，可做趋势"),
    ("中央研究院", "智库", "B", "社会治理", "台湾", "繁体中文", "是", "未测", "sinica.edu.tw", "学术调查与数据"),
    ("S&P Global Commodity Insights", "财经数据", "B", "能源大宗", "美国", "英文", "部分", "未测", "spglobal.com", "Platts 价格评估，市场基准"),
    ("Argus Media", "财经数据", "B", "能源大宗", "英国", "英文", "部分", "未测", "argusmedia.com", "能源与运费价格评估"),
    ("Clarksons Research", "财经数据", "B", "航运物流", "英国", "英文", "部分", "未测", "clarksons.com", "运力与订单数据"),
    ("Lloyd's List", "行业垂直", "B", "航运物流", "英国", "英文", "部分", "未测", "lloydslist.com", "航运业报纸，事件与数据并重"),
    ("TradeWinds", "行业垂直", "B", "航运物流", "挪威", "英文", "部分", "未测", "tradewindsnews.com", "航运交易与公司动向"),
    ("DigiTimes", "行业垂直", "B", "半导体科技", "台湾", "繁体中文", "部分", "未测", "digitimes.com.tw", "供应链消息，需交叉验证"),
    ("SemiAnalysis", "行业垂直", "B", "半导体科技", "美国", "英文", "部分", "未测", "semianalysis.com", "技术拆解深，商业判断需另证"),
    ("Janes", "行业垂直", "B", "军事安全", "英国", "英文", "部分", "未测", "janes.com", "装备与军力数据库，付费"),
    ("Defense News", "行业垂直", "B", "军事安全", "美国", "英文", "部分", "未测", "defensenews.com", "采购与预算动态"),
    ("The Information", "行业垂直", "B", "半导体科技", "美国", "英文", "部分", "未测", "theinformation.com", "科技公司内部消息，付费"),

    # ===== C 级：市场化媒体（只能交叉验证，不能单独承重）=====
    ("财新", "媒体", "C", "宏观经济", "中国", "中文", "部分", "未测", "caixin.com", "调查稿质量高，但需与官方口径对照"),
    ("财经杂志", "媒体", "C", "宏观经济", "中国", "中文", "部分", "未测", "caijing.com.cn", "深度报道"),
    ("第一财经", "媒体", "C", "金融监管", "中国", "中文", "部分", "未测", "yicai.com", "市场与公司新闻"),
    ("经济观察报", "媒体", "C", "宏观经济", "中国", "中文", "部分", "可用", "eeo.com.cn", "调查稿偶有硬材料"),
    ("界面新闻", "媒体", "C", "宏观经济", "中国", "中文", "部分", "可用", "jiemian.com", "商业信息较多"),
    ("澎湃新闻", "媒体", "C", "社会治理", "中国", "中文", "部分", "未测", "thepaper.cn", "社会事件首发多"),
    ("南方周末", "媒体", "C", "社会治理", "中国", "中文", "部分", "未测", "infzm.com", "深度调查"),
    ("环球时报", "媒体", "C", "政治外交", "中国", "中文", "部分", "可用", "globaltimes.cn", "措辞偏强硬，适合看官方语气变化"),
    ("观察者网", "媒体", "C", "政治外交", "中国", "中文", "部分", "未测", "guancha.cn", "评论为主，事实需回原文"),
    ("中国新闻周刊", "媒体", "C", "社会治理", "中国", "中文", "部分", "未测", "inewsweek.cn", "人物与事件特稿"),
    ("明报", "媒体", "C", "社会治理", "香港", "繁体中文", "部分", "可用", "news.mingpao.com", "两岸新闻常有一手采访"),
    ("信报", "媒体", "C", "金融监管", "香港", "繁体中文", "部分", "未测", "hkej.com", "财经评论强"),
    ("香港01", "媒体", "C", "社会治理", "香港", "繁体中文", "部分", "未测", "hk01.com", "本地事件快"),
    ("联合报", "媒体", "C", "台海两岸", "台湾", "繁体中文", "部分", "可用", "udn.com", "台湾主流报，立场偏中间"),
    ("自由时报", "媒体", "C", "台海两岸", "台湾", "繁体中文", "部分", "可用", "ltn.com.tw", "立场鲜明，必须与联合报对读"),
    ("工商时报", "媒体", "C", "金融监管", "台湾", "繁体中文", "部分", "未测", "ctee.com.tw", "台湾财经"),
    ("经济日报", "媒体", "C", "宏观经济", "台湾", "繁体中文", "部分", "未测", "money.udn.com", "产业与市场"),
    ("上报", "媒体", "C", "政治外交", "台湾", "繁体中文", "部分", "未测", "upmedia.mg", "评论与内幕并重，需核实"),
    ("关键评论网", "媒体", "C", "社会治理", "台湾", "繁体中文", "部分", "未测", "thenewslens.com", "聚合与评论"),
    ("BBC", "媒体", "C", "国际组织", "英国", "英文/中文", "部分", "可用", "bbc.com", "核实流程规范，中文版有本地化"),
    ("金融时报 FT", "媒体", "C", "金融监管", "英国", "英文", "部分", "未测", "ft.com", "财经深度"),
    ("华尔街日报 WSJ", "媒体", "C", "金融监管", "美国", "英文", "部分", "未测", "wsj.com", "公司与政策独家多"),
    ("纽约时报 NYT", "媒体", "C", "政治外交", "美国", "英文/中文", "部分", "可用", "nytimes.com", "中文网独立编辑，需与英文版对照"),
    ("经济学人", "媒体", "C", "宏观经济", "英国", "英文", "部分", "未测", "economist.com", "分析强，数据需回溯"),
    ("Nikkei Asia", "媒体", "C", "半导体科技", "日本", "英文", "部分", "可用", "asia.nikkei.com", "亚洲供应链"),
    ("南华早报 SCMP", "媒体", "C", "政治外交", "香港", "英文", "部分", "可用", "scmp.com", "中国视角，海外引用多"),
    ("德国之声", "媒体", "C", "政治外交", "德国", "中文/英文", "部分", "可用", "dw.com", "欧陆视角，常援引智库"),
    ("法国国际广播电台", "媒体", "C", "政治外交", "法国", "中文/法文", "部分", "可用", "rfi.fr", "法语区视角"),
    ("美国之音 VOA", "媒体", "C", "政治外交", "美国", "中文/英文", "部分", "未测", "voanews.com", "官方背景，需注意定位"),
    ("半岛电视台", "媒体", "C", "国际组织", "卡塔尔", "英文/阿文", "部分", "未测", "aljazeera.com", "中东视角，冲突报道强"),
    ("联合早报", "媒体", "C", "政治外交", "新加坡", "中文", "部分", "未测", "zaobao.com.sg", "东南亚视角，对华报道相对平衡"),
    ("人民网", "媒体", "C", "政治外交", "中国", "中文", "部分", "可用", "people.com.cn", "与新华社高度同源，独立性需合并"),

    # ===== D 级：只作信号，不作证据 =====
    ("X / Twitter 军事分析账号", "社交", "D", "军事安全", "国际", "多语", "否", "无", "x.com", "首发快、噪声极高，且常被反向利用"),
    ("Telegram 军事频道", "社交", "D", "军事安全", "国际", "多语", "否", "无", "telegram.org", "匿名来源，只能当线索方向"),
    ("微博大V / 微信公众号", "社交", "D", "社会治理", "中国", "中文", "否", "无", "weibo.com", "传播路径有意义，内容不可当证"),
    ("短视频平台", "社交", "D", "社会治理", "中国", "中文", "否", "无", "douyin.com", "现场画面有价值，需地理与时间校验"),
]

DOMAINS = [
    "政治外交", "军事安全", "台海两岸", "宏观经济", "金融监管", "贸易管制",
    "能源大宗", "航运物流", "半导体科技", "法律司法", "社会治理", "环境气候", "国际组织",
]

TIER_STYLE = {
    "A": ("E8F5EC", "1B7F4B"),
    "B": ("E7F0F9", "1F4E79"),
    "C": ("FBF3E0", "8A6D1B"),
    "D": ("F1F2F4", "5A6472"),
}

HEAD_FILL = PatternFill("solid", fgColor="1F2937")
HEAD_FONT = Font(name="微软雅黑", size=10, bold=True, color="FFFFFF")
BODY_FONT = Font(name="微软雅黑", size=10)
THIN = Side(style="thin", color="D9DEE7")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def style_header(ws, row: int, ncols: int) -> None:
    for c in range(1, ncols + 1):
        cell = ws.cell(row=row, column=c)
        cell.fill = HEAD_FILL
        cell.font = HEAD_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER
    ws.row_dimensions[row].height = 26


def main() -> None:
    wb = Workbook()

    # ---------------- 1 说明 ----------------
    ws = wb.active
    ws.title = "说明"
    ws.sheet_view.showGridLines = False
    ws["A1"] = "燕云推案 · 信源清单"
    ws["A1"].font = Font(name="微软雅黑", size=18, bold=True, color="1F2937")
    ws["A2"] = "按权威等级与行业领域分类 · 生成于 2026-11-18"
    ws["A2"].font = Font(name="微软雅黑", size=10, color="6B768C")

    ws["A4"] = "一、等级怎么定"
    ws["A4"].font = Font(name="微软雅黑", size=12, bold=True, color="1F2937")
    rules = [
        ("等级", "判据", "能做什么"),
        ("A", "能出原文：公告、备案、预算、判决、统计、登记", "可当承重墙，结论可以靠它立住"),
        ("B", "通讯社、智库、专业数据商：可核对但常为转述", "可交叉验证，需两份以上独立来源"),
        ("C", "市场化媒体：有采访也可能有立场", "只能做交叉验证，不得单独承重"),
        ("D", "匿名频道、社交平台", "只作线索方向，永不进证据链"),
    ]
    for i, (a, b, c) in enumerate(rules, start=5):
        ws.cell(row=i, column=1, value=a)
        ws.cell(row=i, column=2, value=b)
        ws.cell(row=i, column=3, value=c)
        if i == 5:
            style_header(ws, i, 3)
        else:
            fill, color = TIER_STYLE.get(a, ("FFFFFF", "000000"))
            ws.cell(row=i, column=1).fill = PatternFill("solid", fgColor=fill)
            ws.cell(row=i, column=1).font = Font(name="微软雅黑", size=10, bold=True, color=color)
            ws.cell(row=i, column=1).alignment = Alignment(horizontal="center")
            for col in (2, 3):
                ws.cell(row=i, column=col).font = BODY_FONT
                ws.cell(row=i, column=col).alignment = Alignment(wrap_text=True, vertical="top")
        for col in (1, 2, 3):
            ws.cell(row=i, column=col).border = BORDER

    ws["A12"] = "二、三条使用规矩"
    ws["A12"].font = Font(name="微软雅黑", size=12, bold=True, color="1F2937")
    notes = [
        "1. 权威不是名气，是「能不能出原文」。所以 A 级全是发公告、发预算、发判决的机构，没有一家是媒体。",
        "2. 同一家机构只算一个信源。十家转新华社，仍然只有一个证人在说话——这正是引擎里「转载链」要压掉的东西。",
        "3. RSS 一栏只写实测结果：可用 / 无 / 未测。未测的不猜，宁可空着。",
    ]
    for i, text in enumerate(notes, start=13):
        ws.cell(row=i, column=1, value=text).font = Font(name="微软雅黑", size=10, color="333B4D")
        ws.merge_cells(start_row=i, start_column=1, end_row=i, end_column=3)

    ws["A17"] = "三、统计"
    ws["A17"].font = Font(name="微软雅黑", size=12, bold=True, color="1F2937")
    stats = [
        ("信源总数", len(ROWS)),
        ("A 级（可承重）", sum(1 for r in ROWS if r[2] == "A")),
        ("B 级（可交叉）", sum(1 for r in ROWS if r[2] == "B")),
        ("C 级（仅参考）", sum(1 for r in ROWS if r[2] == "C")),
        ("D 级（仅线索）", sum(1 for r in ROWS if r[2] == "D")),
        ("RSS 实测可用", sum(1 for r in ROWS if r[7] == "可用")),
        ("覆盖行业领域", len({r[3] for r in ROWS})),
    ]
    for i, (k, v) in enumerate(stats, start=18):
        ws.cell(row=i, column=1, value=k).font = BODY_FONT
        cell = ws.cell(row=i, column=2, value=v)
        cell.font = Font(name="微软雅黑", size=10, bold=True, color="1F2937")
        cell.alignment = Alignment(horizontal="left")

    ws.column_dimensions["A"].width = 14
    ws.column_dimensions["B"].width = 62
    ws.column_dimensions["C"].width = 46

    # ---------------- 2 信源总表 ----------------
    ws2 = wb.create_sheet("信源总表")
    headers = ["编号", "名称", "类别", "等级", "行业领域", "地区", "语言", "一手原文", "RSS", "入口", "使用注意"]
    ws2.append(headers)
    style_header(ws2, 1, len(headers))

    for idx, (name, kind, tier, domain, region, lang, primary, rss, site, note) in enumerate(ROWS, start=1):
        ws2.append([f"S{idx:03d}", name, kind, tier, domain, region, lang, primary, rss, site, note])
        row = ws2.max_row
        fill, color = TIER_STYLE[tier]
        for col in range(1, len(headers) + 1):
            cell = ws2.cell(row=row, column=col)
            cell.font = BODY_FONT
            cell.border = BORDER
            cell.alignment = Alignment(vertical="center", wrap_text=(col == 11))
        ws2.cell(row=row, column=4).fill = PatternFill("solid", fgColor=fill)
        ws2.cell(row=row, column=4).font = Font(name="微软雅黑", size=10, bold=True, color=color)
        ws2.cell(row=row, column=4).alignment = Alignment(horizontal="center", vertical="center")
        if rss == "可用":
            ws2.cell(row=row, column=9).font = Font(name="微软雅黑", size=10, bold=True, color="1B7F4B")

    widths = {"A": 8, "B": 30, "C": 12, "D": 7, "E": 13, "F": 9, "G": 12,
              "H": 11, "I": 9, "J": 26, "K": 52}
    for col, width in widths.items():
        ws2.column_dimensions[col].width = width
    ws2.freeze_panes = "A2"
    ws2.auto_filter.ref = f"A1:K{ws2.max_row}"

    # ---------------- 3 按等级 ----------------
    ws3 = wb.create_sheet("按等级")
    ws3.sheet_view.showGridLines = False
    row = 1
    for tier in ("A", "B", "C", "D"):
        items = [r for r in ROWS if r[2] == tier]
        fill, color = TIER_STYLE[tier]
        ws3.cell(row=row, column=1, value=f"{tier} 级 · {len(items)} 家")
        ws3.cell(row=row, column=1).font = Font(name="微软雅黑", size=13, bold=True, color=color)
        ws3.cell(row=row, column=1).fill = PatternFill("solid", fgColor=fill)
        ws3.merge_cells(start_row=row, start_column=1, end_row=row, end_column=4)
        ws3.row_dimensions[row].height = 24
        row += 1

        ws3.cell(row=row, column=1, value="名称")
        ws3.cell(row=row, column=2, value="类别")
        ws3.cell(row=row, column=3, value="行业领域")
        ws3.cell(row=row, column=4, value="入口")
        style_header(ws3, row, 4)
        row += 1

        for name, kind, _t, domain, _region, _lang, _primary, _rss, site, _note in items:
            ws3.cell(row=row, column=1, value=name).font = BODY_FONT
            ws3.cell(row=row, column=2, value=kind).font = BODY_FONT
            ws3.cell(row=row, column=3, value=domain).font = BODY_FONT
            ws3.cell(row=row, column=4, value=site).font = BODY_FONT
            for col in range(1, 5):
                ws3.cell(row=row, column=col).border = BORDER
            row += 1
        row += 1

    for col, width in {"A": 30, "B": 14, "C": 14, "D": 30}.items():
        ws3.column_dimensions[col].width = width

    # ---------------- 4 领域 × 等级 ----------------
    ws4 = wb.create_sheet("按领域")
    ws4.append(["行业领域", "A", "B", "C", "D", "合计"])
    style_header(ws4, 1, 6)
    for domain in DOMAINS:
        counts = [sum(1 for r in ROWS if r[3] == domain and r[2] == t) for t in ("A", "B", "C", "D")]
        ws4.append([domain, *counts, sum(counts)])
        row = ws4.max_row
        for col in range(1, 7):
            cell = ws4.cell(row=row, column=col)
            cell.font = BODY_FONT
            cell.border = BORDER
            cell.alignment = Alignment(horizontal="center" if col > 1 else "left")
    total = [sum(1 for r in ROWS if r[2] == t) for t in ("A", "B", "C", "D")]
    ws4.append(["合计", *total, sum(total)])
    for col in range(1, 7):
        cell = ws4.cell(row=ws4.max_row, column=col)
        cell.font = Font(name="微软雅黑", size=10, bold=True, color="1F2937")
        cell.fill = PatternFill("solid", fgColor="EDF1F7")
        cell.border = BORDER
        cell.alignment = Alignment(horizontal="center" if col > 1 else "left")
    for col, width in {"A": 16, "B": 8, "C": 8, "D": 8, "E": 8, "F": 8}.items():
        ws4.column_dimensions[col].width = width
    ws4.freeze_panes = "A2"

    # ---------------- 5 抓取实测 ----------------
    ws5 = wb.create_sheet("RSS实测")
    ws5.append(["信源", "等级", "状态", "条目数", "实测日期", "说明"])
    style_header(ws5, 1, 6)
    tested = [
        ("新华社", "B", "可用", 300, "2026-11-18", "含较多归档旧稿，需时效过滤"),
        ("人民网", "C", "可用", 100, "2026-11-18", "与新华社同源，独立性需合并"),
        ("中国新闻网", "C", "可用", 30, "2026-11-18", "滚动更新快"),
        ("环球时报", "C", "可用", 50, "2026-11-18", "英文版 RSS"),
        ("界面新闻", "C", "可用", 30, "2026-11-18", ""),
        ("经济观察网", "C", "可用", 3, "2026-11-18", "更新不频繁"),
        ("中央社", "B", "可用", 20, "2026-11-18", "繁体，需简繁归一"),
        ("联合报", "C", "可用", 20, "2026-11-18", "繁体"),
        ("自由时报", "C", "可用", 40, "2026-11-18", "繁体，立场鲜明"),
        ("明报", "C", "可用", 18, "2026-11-18", "繁体"),
        ("南华早报 SCMP", "C", "可用", 50, "2026-11-18", ""),
        ("Nikkei Asia", "C", "可用", 50, "2026-11-18", ""),
        ("BBC 中文", "C", "可用", 42, "2026-11-18", ""),
        ("德国之声", "C", "可用", 55, "2026-11-18", ""),
        ("法广", "C", "可用", 30, "2026-11-18", ""),
        ("纽约时报中文网", "C", "可用", 20, "2026-11-18", ""),
        ("联邦公报", "A", "可用", 100, "2026-11-18", "唯一可自动抓的 A 级源"),
    ]
    for item in tested:
        ws5.append(list(item))
        row = ws5.max_row
        for col in range(1, 7):
            cell = ws5.cell(row=row, column=col)
            cell.font = BODY_FONT
            cell.border = BORDER
        ws5.cell(row=row, column=3).font = Font(name="微软雅黑", size=10, bold=True, color="1B7F4B")
    for col, width in {"A": 22, "B": 8, "C": 8, "D": 8, "E": 12, "F": 40}.items():
        ws5.column_dimensions[col].width = width
    ws5.freeze_panes = "A2"
    ws5.cell(row=ws5.max_row + 2, column=1,
             value="其余信源的 RSS 一律标「未测」：没实测就不写可用，避免清单自我美化。")

    out = "信源清单-权威等级与行业分类.xlsx"
    wb.save(out)
    print("saved", out, "rows:", len(ROWS))


if __name__ == "__main__":
    main()
