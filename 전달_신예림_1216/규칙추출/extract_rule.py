# -*- coding: utf-8 -*-
"""
인물–유산 규칙 기반 추출 (기준선 baseline) — 담당: 신예림

실행 (Windows 명령 프롬프트, 이 파일이 있는 폴더에서):
    python extract_rule.py "C:\\...\\heritage_raw.json"

결과 (같은 폴더에 utf-8-sig CSV로 저장):
    rule_인물유산.csv     — 본 결과. 칸: heritage_id / heritage_name / person_name /
                            mention / relation / role / evidence / source
    rule_제외로그.csv     — 제외 목록 때문에 지운 표기 (검산이 어긋날 때 여기서 확인)
    rule_김춘추_당시지위.csv — 김춘추 언급별 당시지위 (즉위 전 / 사후)
    rule_연호표기_검토.csv — "문무왕 19년"처럼 연도로만 나온 쌍 (사람이 판정)
"""
import csv
import json
import re
import sys

import rule_config as cfg

MASK_CHAR = "□"   # 지운 글자 자리에 넣는 문자. 글자 수를 그대로 두어야 위치가 안 밀린다


# ─────────────────────────── 1. 데이터 읽기 ───────────────────────────
def load_heritage(path):
    """heritage_raw.json을 읽어 [{id, name, content}, ...] 로 돌려준다.
    파일이 리스트([...])든 {"items": [...]} 같은 딕셔너리든 둘 다 받는다."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict):                     # 딕셔너리면 안에 있는 리스트를 찾는다
        data = next(v for v in data.values() if isinstance(v, list))
    rows = []
    for d in data:
        rows.append({
            "id": str(d.get("id", "")),
            "name": (d.get("ccbaMnm1") or "").strip(),
            "content": (d.get("content") or "").strip(),
        })
    return rows


def split_sentences(text):
    """설명문을 문장 단위로 자른다. 마침표·물음표 뒤 공백이나 줄바꿈에서 자름."""
    parts = re.split(r"(?<=[.?!。])\s+|\n+", text)
    return [p.strip() for p in parts if p.strip()]


# ─────────────────────────── 2. 제외 목록 지우기 ───────────────────────────
def mask_text(text, heritage_name, log):
    """② 제외 표기를 □로 덮는다. 지운 건 log에 남긴다.
    지우지 않고 □로 덮는 이유: 원문 문장(evidence)은 그대로 쓰고, 매칭만 막기 위해서."""
    def cover(m, reason):
        log.append((m.group(0), reason))
        return MASK_CHAR * len(m.group(0))

    for pattern, keep_if_in_name, reason in cfg.MASKS:
        if keep_if_in_name and keep_if_in_name in heritage_name:
            continue                                   # 예: '성덕대왕신종' 유산 자신은 지우지 않음
        text = re.sub(pattern, lambda m: cover(m, reason), text)
    return text


def is_michu_artifact(heritage_name, content):
    """미추왕릉(지구)에서 발견·출토된 유물인지 (미추왕릉 유산 자신은 아님)"""
    return "미추왕릉" not in heritage_name and re.search(cfg.MICHU_ARTIFACT, content) is not None


# ─────────────────────────── 3. 인물 표기 찾기 ───────────────────────────
def build_terms():
    """모든 별칭을 (정규식, 대표이름, 종류) 목록으로 만든다.
    긴 표기부터 찾게 정렬: '태종무열왕'을 '무열왕'보다 먼저 잡아야 한 번만 뽑힌다."""
    terms = []
    for person, info in cfg.PERSONS.items():
        for kind in ("main", "strong", "weak"):
            for word in info.get(kind, []):
                terms.append((re.escape(word), person, kind, len(word)))
        for rx in info.get("regex", []):
            terms.append((rx, person, "strong", 2))
    terms.sort(key=lambda t: -t[3])
    return terms


TERMS = build_terms()


def find_mentions(text):
    """한 문장(또는 유산명)에서 인물 표기를 모두 찾는다.
    이미 잡힌 자리와 겹치면 건너뛴다 (예: '문원공 회재 이언적'은 세 표기지만 겹치지 않으니 셋 다 잡히고,
    나중에 대표 이름으로 묶이므로 이언적 한 명이 된다)."""
    taken = []      # 이미 잡힌 (시작, 끝) 자리
    found = []      # (대표이름, 표기, 종류, 시작, 끝)
    for rx, person, kind, _ in TERMS:
        for m in re.finditer(rx, text):
            s, e = m.span()
            if any(s < te and ts < e for ts, te in taken):
                continue
            taken.append((s, e))
            found.append((person, m.group(0), kind, s, e))
    return found


# ─────────────────────────── 4. 관계 판정 ───────────────────────────
def relation_from_name(heritage_name):
    """유산명만 보고 정하는 관계 (인물이 유산명 안에 있을 때만 씀)"""
    name = heritage_name.replace(" ", "")
    for pattern, rel, role in cfg.NAME_RULES:
        if re.search(pattern, name):
            return rel, role
    return None


def built_role(sentence, after_me):
    """BUILT_BY의 세부 role을 정한다.
    '건의'는 그 말을 한 사람에게만 붙여야 해서, 내 이름 바로 뒤 구간(after_me)에서만 찾는다.
    예) "문무왕이 계책을 묻자 명랑법사가 건의하여 … 짓게 하였다"
        → 명랑법사 뒤에 '건의' → 창건 건의 / 문무왕 뒤에는 없음 → 문장의 '짓게' → 창건 발원"""
    suggest_rx, suggest_role = cfg.BUILT_ROLES[0]
    if re.search(suggest_rx, after_me):
        return suggest_role
    for pattern, role in cfg.BUILT_ROLES[1:]:
        if re.search(pattern, sentence):
            return role


def relations_from_sentence(sentence, heritage_name, after_me):
    """설명문 한 문장에서 정하는 관계 목록. 하나도 없으면 빈 목록."""
    rels = []
    if re.search(cfg.SHRINE_NAME, heritage_name) and re.search(cfg.SHRINE_WORDS, sentence):
        rels.append(("HONORS", "제향"))
    if re.search(cfg.LIVED_WORDS, sentence):
        rels.append(("LIVED_IN", "거주"))
    elif re.search(cfg.BUILT_WORDS, sentence):     # '지은 집'은 거주로 먼저 잡고 창건으로는 안 봄
        rels.append(("BUILT_BY", built_role(sentence, after_me)))
    return rels


# ─────────────────────────── 5. 유산 하나 처리 ───────────────────────────
def extract_one(h, logs):
    """유산 하나에서 (인물, relation, role) 행들을 만든다."""
    name, content = h["name"], h["content"]
    # 유산명을 0번 '문장'으로 두고 설명문 문장들을 이어 붙인다
    units = [("name", name)] + [("content", s) for s in split_sentences(content)]
    michu_artifact = is_michu_artifact(name, content)

    hits = []     # (대표이름, 표기, 종류, 어디서, 원문문장, 연호단독여부)
    for where, sent in units:
        mask_log = []
        masked = mask_text(sent, name, mask_log)
        if michu_artifact:                          # 출토 유물이면 이 문서의 '미추왕' 표기를 전부 지움
            masked = re.sub(r"미추왕", lambda m: (mask_log.append((m.group(0), "미추왕릉(지구) 출토 유물")),
                                                 MASK_CHAR * 3)[1], masked)
        for text, reason in mask_log:
            logs["mask"].append([h["id"], name, text, reason, sent])

        for person, mention, kind, s, e in find_mentions(masked):
            year_only = person in cfg.KINGS and re.match(cfg.YEAR_AFTER, masked[e:]) is not None
            hits.append((person, mention, kind, where, sent, year_only, s, e, masked))

    # weak 별칭은 같은 문서에 대표 이름(main)이나 strong 별칭이 있을 때만 인정 (규칙 1)
    sure = {p for p, _, k, *_ in hits if k in ("main", "strong")}
    hits = [x for x in hits if x[2] != "weak" or x[0] in sure]

    rows = []
    for person in dict.fromkeys(x[0] for x in hits):          # 등장 순서 유지하며 중복 제거
        ph = [x for x in hits if x[0] == person]
        mentions = list(dict.fromkeys(x[1] for x in ph))
        content_hits = [x for x in ph if x[3] == "content"]
        first_sentence = content_hits[0][4] if content_hits else name

        # 연호 단독 표기만 있는 쌍은 따로 적어 둔다 (기본은 남겨 두고 사람이 판정)
        if all(x[5] for x in ph):
            logs["year"].append([h["id"], name, person, " | ".join(mentions), first_sentence])

        # 김춘추 당시지위: 무열왕릉처럼 "본명은 김춘추"면 사후(무덤주인), 그 밖은 즉위 전
        for x in ph:
            if x[1] == "김춘추":
                status = "사후(이름 설명)" if re.search(r"본명[은이]?\s*김춘추", x[4]) else "즉위 전"
                logs["chunchu"].append([h["id"], name, x[1], status, x[4]])

        found = {}                                  # (relation, role) → evidence 문장
        if any(x[3] == "name" for x in ph):         # (1) 인물이 유산명에 있으면 유산 종류로
            r = relation_from_name(name)
            if r:
                found[r] = first_sentence
        # (2) 설명문 문장의 낱말로 — 단 (1)에서 이미 정해졌으면 하지 않는다.
        #     이유: '최진립 신도비'의 "최진립을 기리려고 세운 비"에서 '세운'을 보고
        #     최진립을 창건자(BUILT_BY)로 잘못 잡지 않게 하려고.
        if not found:
            for x in content_hits:
                e_, masked = x[7], x[8]          # 내 표기가 끝나는 자리, □로 덮은 문장
                # 같은 문장에서 내 뒤에 나오는 다른 인물까지를 "내 뒤 구간"으로 본다
                nxt = [h[6] for h in hits if h[3] == x[3] and h[4] == x[4] and h[6] >= e_ and h[0] != person]
                after_me = masked[e_:min(nxt)] if nxt else masked[e_:]
                for r in relations_from_sentence(x[4], name, after_me):
                    found.setdefault(r, x[4])
        if not found:                               # (3) 아무것도 아니면 언급
            found[("MENTIONS_PERSON", "언급")] = first_sentence

        for (rel, role), evidence in found.items():
            rows.append({
                "heritage_id": h["id"], "heritage_name": name, "person_name": person,
                "mention": " | ".join(mentions), "relation": rel, "role": role,
                "evidence": evidence, "source": "rule",
            })
    return rows


# ─────────────────────────── 6. 저장·검산 ───────────────────────────
def save_csv(path, header, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:   # 엑셀에서 한글 안 깨지게 utf-8-sig
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def check_counts(rows):
    """인물별 유산 수를 별칭표 기대값과 비교해 출력한다."""
    pairs = {(r["heritage_id"], r["person_name"]) for r in rows}
    print(f"\n유산–인물 쌍 {len(pairs)}개 / 행 {len(rows)}개 (기대 약 {sum(cfg.EXPECTED.values())}쌍)")
    print(f"{'인물':<8}{'결과':>5}{'기대':>5}  차이")
    for person, exp in cfg.EXPECTED.items():
        got = sum(1 for _, p in pairs if p == person)
        mark = "" if got == exp else f"  ← {got - exp:+d} 확인 필요"
        print(f"{person:<8}{got:>5}{exp:>5}{mark}")


def main(json_path):
    sys.stdout.reconfigure(errors="replace")   # 윈도우 콘솔에서 못 찍는 글자가 있어도 멈추지 않게
    heritage = load_heritage(json_path)
    logs = {"mask": [], "year": [], "chunchu": []}
    rows = []
    for h in heritage:
        rows.extend(extract_one(h, logs))

    cols = ["heritage_id", "heritage_name", "person_name", "mention",
            "relation", "role", "evidence", "source"]
    save_csv("rule_인물유산.csv", cols, [[r[c] for c in cols] for r in rows])
    save_csv("rule_제외로그.csv", ["heritage_id", "heritage_name", "지운 표기", "이유", "원문 문장"], logs["mask"])
    save_csv("rule_김춘추_당시지위.csv", ["heritage_id", "heritage_name", "mention", "당시지위", "evidence"], logs["chunchu"])
    save_csv("rule_연호표기_검토.csv", ["heritage_id", "heritage_name", "person_name", "mention", "evidence"], logs["year"])

    print(f"유산 {len(heritage)}건 처리")
    check_counts(rows)
    print("\n저장: rule_인물유산.csv, rule_제외로그.csv, rule_김춘추_당시지위.csv, rule_연호표기_검토.csv")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print('사용법: python extract_rule.py "heritage_raw.json 경로"')
        sys.exit(1)
    main(sys.argv[1])
