# -*- coding: utf-8 -*-
"""
인물–유산 규칙 추출 v2 (12/16 검토 결정 반영) — 담당: 신예림

v1(extract_rule.py)과 다른 점
  - 표기 단계: 연호 단독("문무왕 3년", "선덕여왕 때"), 다른 유산 이름 속 인물("태종무열왕릉비")은 세지 않음
  - 관계 단계: '내 뒤 구간'(내 이름 뒤 ~ 다음 인물 앞)에 있는 낱말로만 판단 → 주어 착오 줄임
               부속 유산·물건 유산·후손·다른 절·비석·"공을 세웠다" 같은 오탐 거르기
               탄생지·무덤·기념·저술 판단 추가
  - 한 유산–인물 쌍에 BUILT_BY는 하나만 남김

실행: python extract_rule_v2.py "heritage_raw.json 경로"
결과: rule_v2_인물유산.csv (칸은 v1과 같음), rule_v2_제외로그.csv
"""
import re
import sys

import rule_config as cfg
import rule_config_v2 as v2
from extract_rule import (load_heritage, split_sentences, mask_text, is_michu_artifact,
                          find_mentions, relation_from_name, save_csv, MASK_CHAR)


# ─────────────────────────── 1. 표기 찾기 (v2 제외 포함) ───────────────────────────
def collect_hits(h, logs):
    """유산 하나에서 인물 표기를 모두 찾는다. 세지 않을 표기는 제외로그에 남기고 뺀다."""
    name, content = h["name"], h["content"]
    name_ns = name.replace(" ", "")
    units = [("name", name)] + [("content", s) for s in split_sentences(content)]
    michu_artifact = is_michu_artifact(name, content)

    hits = []
    for where, sent in units:
        mask_log = []
        masked = mask_text(sent, name, mask_log)
        if michu_artifact:
            masked = re.sub(r"미추왕", lambda m: (mask_log.append((m.group(0), "미추왕릉(지구) 출토 유물")),
                                                 MASK_CHAR * 3)[1], masked)
        for text, reason in mask_log:
            logs.append([h["id"], name, text, reason, sent])

        for person, mention, kind, s, e in find_mentions(masked):
            rest = masked[e:]
            if person in cfg.KINGS and re.match(v2.ERA_AFTER, rest):
                logs.append([h["id"], name, mention + rest[:6], "연호 단독 표기", sent])
                continue
            m = re.match(v2.TOMB_AFTER, rest)
            if m and (mention.replace(" ", "") + m.group(2)[0]) not in name_ns:   # 이 유산 자신의 이름이면 남김
                logs.append([h["id"], name, mention + rest[:4], "다른 유산 이름 속 인물", sent])
                continue
            era_ttae = person in cfg.KINGS and re.match(v2.ERA_TTAE, rest) is not None
            hits.append({"person": person, "mention": mention, "kind": kind, "where": where,
                         "sent": sent, "masked": masked, "s": s, "e": e, "era_ttae": era_ttae})

    # weak 별칭은 같은 문서에 대표 이름이나 strong 별칭이 있을 때만 인정 (v1과 같음)
    sure = {x["person"] for x in hits if x["kind"] in ("main", "strong")}
    return [x for x in hits if x["kind"] != "weak" or x["person"] in sure]


# ─────────────────────────── 2. '내 뒤 구간' 구하기 ───────────────────────────
def strip_paren(text):
    return re.sub(r"\([^)]*\)", "", text).strip()


def after_me(x, hits):
    """내 이름 뒤부터 다음 '다른 인물' 앞까지를 돌려준다. (구간, 요청자인지)
    - "자장과 원효가 머무르면서": 자장 뒤가 '과'로 끝나면 원효 뒤까지 늘린다 (나열)
    - "문무왕이 명랑법사에게 … 짓고": 다음 인물 뒤가 '에게'면 나는 시킨 사람 → 문장 끝까지, 요청자=True"""
    others = sorted((h for h in hits if h["sent"] == x["sent"] and h["where"] == x["where"]
                     and h["person"] != x["person"] and h["s"] >= x["e"]), key=lambda h: h["s"])
    masked = x["masked"]
    if not others:
        return masked[x["e"]:], False
    if strip_paren(masked[others[0]["e"]:]).startswith("에게"):
        return masked[x["e"]:], True
    k = 0
    while k < len(others) and re.search(v2.COORD_END, strip_paren(masked[x["e"]:others[k]["s"]])):
        k += 1                                    # 나열이면 다음 인물 뒤까지 늘림
    end = others[k]["s"] if k < len(others) else len(masked)
    return masked[x["e"]:end], False


# ─────────────────────────── 3. 관계 판정 ───────────────────────────
def is_annex(name):
    ns = name.replace(" ", "")
    return re.search(v2.ANNEX_NAME, ns) is not None and re.search(v2.TEMPLE_NAME_END, ns) is None


def other_temple(sentence, name):
    """문장에 이 유산 이름에 없는 절 이름이 있으면 True"""
    name_ns = name.replace(" ", "")
    for t in re.findall(v2.TEMPLE_IN_TEXT, sentence):
        if any(t.endswith(w) for w in v2.NOT_TEMPLE):   # '명랑법사', '원효대사'는 절 이름 아님
            continue
        if t not in name_ns:
            return True
    return False


def built_role(seg, requester, content):
    if re.search(v2.ROLE_SUGGEST, seg) or strip_paren(seg).startswith("에게"):
        role = "창건 건의"
    elif re.search(v2.ROLE_START, seg):
        role = "창건"
    elif requester or re.search(v2.ROLE_ORDER, seg):
        role = "창건 발원"
    elif re.search(v2.ROLE_FINISH, seg):
        role = "완공"
    else:
        role = "창건"
    if role == "창건" and re.search(v2.UNFINISHED_DOC, content):
        role = "창건 발원"                         # 감은사지: 짓다가 죽고 아들이 완성
    return role


def sentence_relation(x, seg, requester, h):
    """설명문 한 문장(내 뒤 구간 seg)에서 관계 하나를 정한다. 없으면 None. 위에서부터 먼저 걸리는 것."""
    name, sent = h["name"], x["sent"]
    name_ns = name.replace(" ", "")
    obj = re.search(v2.OBJECT_NAME, name_ns) is not None

    if re.match(v2.BIRTH_AFTER, seg) and not re.search(v2.BIRTH_NOT, sent):
        return ("HONORS", "탄생지")
    if not obj and re.search(cfg.SHRINE_NAME, name_ns) and re.search(v2.SHRINE_WORDS_V2, sent):
        return ("HONORS", "제향")
    if (re.match(v2.POSSESSIVE, seg) and re.search(v2.HONOR_WORDS, seg)
            and re.search(v2.BUILT_WORDS_V2, seg)):
        return ("HONORS", "기념")
    if (re.search(v2.TOMB_NAME_END, name_ns) and re.search(v2.TOMB_WORD, seg)
            and not re.search(v2.KIN_WORDS, seg)):
        return ("BURIES", "무덤주인")
    if x["era_ttae"]:
        return None                               # "선덕여왕 때 창건" — 시대 표기라 관계 없음
    if is_annex(name) or obj or re.search(v2.NATURE_NAME, name_ns) or re.match(v2.DESCENDANT, seg):
        return None                               # 부속·물건·나무 유산, 후손이 한 일 → 언급만
    if re.search(v2.DOC_NAME, name_ns) and re.search(v2.WRITE_WORDS, seg):
        return ("WRITTEN_BY", "저술·문서 작성")
    if re.search(v2.LIVED_WORDS_V2, seg):
        return ("LIVED_IN", "거주")
    clean = re.sub(v2.NOT_BUILT, "", seg)
    # "이언적 선생 종가의 일부로 … 세운 건물"처럼 내 이름 뒤가 '의'(소유)면 나는 세운 사람이 아님
    # 단 "자장의 권유로 … 짓게"처럼 건의·발원이면 인정
    possessive_only = (re.match(v2.POSSESSIVE, seg) or re.match(r"^\s*(\([^)]*\))?\s*(선생)?\s*종가", seg)) \
        and not re.search(v2.ROLE_SUGGEST + "|발원", seg)
    if (not possessive_only and re.search(v2.BUILT_WORDS_V2, clean) and not re.search(v2.DIED_BEFORE, seg)
            and not other_temple(sent, name)
            and not (re.search(v2.STELE_OBJECT, sent) and not re.search(v2.STELE_NAME_END, name_ns))):
        return ("BUILT_BY", built_role(seg, requester, h["content"]))
    return None


def extract_one(h, logs):
    hits = collect_hits(h, logs)
    name = h["name"]
    rows = []
    for person in dict.fromkeys(x["person"] for x in hits):
        ph = [x for x in hits if x["person"] == person]
        mentions = list(dict.fromkeys(x["mention"] for x in ph))
        content_hits = [x for x in ph if x["where"] == "content"]
        first_sentence = content_hits[0]["sent"] if content_hits else name

        found = {}
        # (1) 인물이 유산명에 있으면 유산 종류로 (물건 유산은 제외)
        if any(x["where"] == "name" for x in ph) and not re.search(v2.OBJECT_NAME, name.replace(" ", "")):
            r = relation_from_name(name)
            if r:
                found[r] = first_sentence
        # (2) 아니면 설명문 문장마다 '내 뒤 구간'으로
        if not found:
            for x in content_hits:
                # "우재 손중돈 선생의 손자 …"처럼 별칭과 본명이 붙어 나오면 뒤쪽 표기 기준으로 본다
                if any(y["sent"] == x["sent"] and x["e"] <= y["s"] <= x["e"] + 3 for y in ph):
                    continue
                seg, requester = after_me(x, hits)
                r = sentence_relation(x, seg, requester, h)
                if r:
                    found.setdefault(r, x["sent"])
        # 제향 대상은 그 서원·사당을 세운 사람이 아님 → BUILT_BY 지움
        if ("HONORS", "제향") in found:
            found = {k: v for k, v in found.items() if k[0] != "BUILT_BY"}
        # BUILT_BY는 하나만 (먼저 나온 것)
        seen_built = False
        for k in list(found):
            if k[0] == "BUILT_BY":
                if seen_built:
                    del found[k]
                seen_built = True
        if not found:
            found[("MENTIONS_PERSON", "언급")] = first_sentence

        for (rel, role), evidence in found.items():
            rows.append({"heritage_id": h["id"], "heritage_name": name, "person_name": person,
                         "mention": " | ".join(mentions), "relation": rel, "role": role,
                         "evidence": evidence, "source": "rule"})
    return rows


# ─────────────────────────── 4. 실행 ───────────────────────────
def check_counts(rows):
    pairs = {(r["heritage_id"], r["person_name"]) for r in rows}
    print(f"\n유산–인물 쌍 {len(pairs)}개 / 행 {len(rows)}개 (정답셋 {sum(v2.EXPECTED_V2.values())}쌍)")
    print(f"{'인물':<8}{'결과':>5}{'정답':>5}  차이")
    for person, exp in v2.EXPECTED_V2.items():
        got = sum(1 for _, p in pairs if p == person)
        mark = "" if got == exp else f"  ← {got - exp:+d} 확인 필요"
        print(f"{person:<8}{got:>5}{exp:>5}{mark}")


def main(json_path):
    sys.stdout.reconfigure(errors="replace")
    heritage = load_heritage(json_path)
    logs, rows = [], []
    for h in heritage:
        rows.extend(extract_one(h, logs))
    cols = ["heritage_id", "heritage_name", "person_name", "mention",
            "relation", "role", "evidence", "source"]
    save_csv("rule_v2_인물유산.csv", cols, [[r[c] for c in cols] for r in rows])
    save_csv("rule_v2_제외로그.csv", ["heritage_id", "heritage_name", "지운 표기", "이유", "원문 문장"], logs)
    print(f"유산 {len(heritage)}건 처리")
    check_counts(rows)
    print("\n저장: rule_v2_인물유산.csv, rule_v2_제외로그.csv")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print('사용법: python extract_rule_v2.py "heritage_raw.json 경로"')
        sys.exit(1)
    main(sys.argv[1])
