# 目印の候補 P(資料では人が選んだ300語。ここでは試作として具体物と抽象語を半々で約150語ずつ手で選んだ)
JA = """海 時計 祭り 病院 雷 約束 パン 山 川 森 砂漠 雪 雨 風 太陽 月 星 宇宙 火山 島
犬 猫 鳥 魚 馬 虫 花 桜 米 茶 酒 肉 卵 果物 野菜 寿司 カレー ラーメン 菓子 牛乳
電車 飛行機 自転車 船 道路 橋 駅 空港 学校 図書館 教会 神社 城 工場 市場 銀行 刑務所 劇場 公園 台所
本 新聞 手紙 写真 映画 音楽 歌 絵 楽器 ピアノ ギター 太鼓 カメラ 電話 鉛筆 鏡 鍵 財布 帽子 靴
服 眼鏡 椅子 机 窓 扉 階段 屋根 布団 傘 時間 歴史 未来 記憶 夢 希望 恐怖 怒り 愛 友情
自由 平和 戦争 正義 秘密 嘘 真実 運命 勇気 孤独 冒険 旅 挑戦 勝利 失敗 成功 努力 才能 知識 科学
数学 宗教 法律 政治 経済 芸術 文化 言葉 沈黙 笑顔 涙 誕生 死 病気 健康 睡眠 食事 料理 掃除 買い物
結婚 卒業 試験 会議 契約 選挙 事故 火事 地震 洪水 革命 魔法 機械 電気 情報 お金 宝石 金属 炎 氷"""
EN = """ocean clock festival hospital thunder promise bread mountain river forest desert snow rain wind sun moon star space volcano island
dog cat bird fish horse insect flower cherry rice tea wine meat egg fruit vegetable sushi curry noodle candy milk
train airplane bicycle ship road bridge station airport school library church temple castle factory market bank prison theater park kitchen
book newspaper letter photograph movie music song painting instrument piano guitar drum camera telephone pencil mirror key wallet hat shoe
clothing glasses chair desk window door stairs roof blanket umbrella time history future memory dream hope fear anger love friendship
freedom peace war justice secret lie truth destiny courage loneliness adventure journey challenge victory failure success effort talent knowledge science
mathematics religion law politics economy art culture language silence smile tears birth death disease health sleep meal cooking cleaning shopping
marriage graduation exam meeting contract election accident fire earthquake flood revolution magic machine electricity information money jewel metal flame ice"""


def pool(lang):
    return (JA if lang == "ja" else EN).split()
