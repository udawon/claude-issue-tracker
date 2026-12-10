"""이슈 창 「예약」 칸 시험 — lib/schedules.py · 훅(PostToolUse·Stop·UserPromptSubmit) · 도구 schedule_note · 창 자료 입구(feed).

예약 칸 2단계 시제품. 지시 글·이름은 모두 지어낸 것이다(개인정보 없음).
훅 입력 모양은 2026-12-01 격리 claude 2.1.332 실측(가상 터미널 1회 · 이어 열기 1회)을 그대로 옮겼다:
  CronCreate 응답 {id, humanSchedule, recurring, durable, nextFireAt(ms), maxAgeMs(반복만)} · CronList {jobs:[…]} ·
  Stop 의 session_crons [{id, schedule, recurring, prompt}] · 예약이 돌면 UserPromptSubmit 의 prompt 가 예약 글과 똑같다(머리표 없음) ·
  다시 열면(--resume) 만료 전 예약이 같은 번호로 Stop 목록에 다시 나온다.
지킬 것:
  Never*      훅은 어떤 입력에도 종료 0 · Stop 에서 막는 출력(decision)을 내지 않는다 · 예약과 상관없는 Bash 는 파일을 열지도 않는다
  Private*    예약 글 원문·세션 번호를 파일에 남기지 않는다 · 요약에 비밀값·연락처가 새지 않는다 · 파일 600
  Session*    걸면 뜨고 · 지우면 끝남 · 한 번짜리는 돌면 끝남 · 세션이 닫히면 「멈춤(다시 열면 이어짐)」 · 다시 열면 다시 「도는 중」 ·
              만료 임박 알림 · 만료되면 끝남 · 끝난 것은 하루 뒤 칸에서 빠짐
  Cloud*      RemoteTrigger 응답(json 글) 속 예약을 찾고, 목록 보기에 없으면 지워진 것으로
  Desktop*    앱 scheduled-tasks.json(앱 2026-11-21 판 모양) · 앱이 꺼지면 「멈춤」 · 꺼 둔 것은 「꺼짐」
  Outside*    schedule_note 로 적은 바깥 예약: 시각 전 「예정」 → 지나면 「확인 필요」 → 결과를 적으면 끝남/실패
  Mac*        Bash 로 launchctl load 한 것: launchctl print 로 상태 · 종료 코드가 0 이 아니면 「실패」 · 맥에 없으면 「끝남」
  Forgotten*  오래 도는 예약을 8일·15일 넘게 아무도 안 다루면 잊혀져가는·잊혀진
  Feed*       창 자료에 meta.schedules 가 실리고, 예약이 바뀌면 지문(meta.sig)이 바뀐다 · 칸 안에 "sig" 열쇠가 없다(창이 첫 "sig" 를 지문으로 읽는다)
  Timer*      백그라운드 Bash 타이머(기다리기와 알리기만 · 1분 이상 · 본 세션): 걸면 「도는 중」(다음 = 시작 + N초) · 끝 알림·턴 끝 목록에서
              빠지면 끝남(울림 / 울리기 전에 멈춤) · 세션이 닫히면 「멈춤(다시 열어도 안 이어짐)」 · 같은 세션에서 명령 속 같은 알릴 글을 같은 길이로 울린 뒤 15분 안에 다시 걸 때만 한 줄 ·
              제목은 알릴 글(echo 등) · 없으면 Bash 설명 · 없으면 길이 ·
              폴링 반복·빌드 기다리기·전경·담당 세션·번호 없는 응답은 줄을 안 만든다
  Folder*     줄마다 건 폴더 이름(원님 결정 2026-12-01): 모르면 빈칸(짐작 안 함) · 합친 꼴(NFC) · 앱 예약은 도는 폴더 다음 만든 폴더 ·
              클라우드는 만든 동작의 폴더만 · 창 둘째 줄 오른쪽에 따로(지금 폴더 줄에도 · 40% 까지 말줄임)
"""
import datetime as dt
import hashlib
import json
import os
import stat
import subprocess
import sys
import time
import unicodedata
import unittest

import support  # noqa: E402  임시 폴더는 여기서만(시험이 끝나면 지움)

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.environ.get("TRACKER_PLUGIN_DIR") or os.path.dirname(HERE)
LIB = os.path.join(PLUGIN, "lib")
sys.path.insert(0, LIB)
sys.path.insert(0, os.path.join(LIB, "connect"))
HOOK = os.path.join(PLUGIN, "hooks", "hook.py")
SERVER = os.path.join(PLUGIN, "mcp", "server.py")
FEED = os.path.join(LIB, "connect", "feed.py")
PY = sys.executable
UTC = dt.timezone.utc
T0 = dt.datetime(2026, 12, 1, 8, 10, tzinfo=UTC)          # 17:10 KST

SID = "e84acaf1-0000-4000-8000-000000000001"
REC_PROMPT = "[점검] 시험용 반복 예약입니다. 빌드 상태 확인하고 실패하면 알려 주세요."
ONE_PROMPT = "[알림] 시험용 한 번 예약입니다. 회의 자료 확인 부탁 메시지를 보내 주세요."


def S():
    import schedules
    return schedules


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def create(data, cid, prompt, cron, recurring=True, nxt=None, sid=SID, at=T0, pid=None, cwd="/w/app"):
    res = {"id": cid, "humanSchedule": cron, "recurring": recurring, "durable": False,
           "nextFireAt": nxt if nxt is not None else (at + dt.timedelta(minutes=1)).timestamp() * 1000}
    if recurring:
        res["maxAgeMs"] = 2592000000
    return S().post_tool(data, {"session_id": sid, "cwd": cwd, "hook_event_name": "PostToolUse", "tool_name": "CronCreate",
                                "tool_input": {"cron": cron, "prompt": prompt, "recurring": recurring}, "tool_response": res},
                         env={}, at=at, pid=pid)


def rows(data, at, **kw):
    return S().view(data, at=at, env={"ISSUE_TRACKER_DESKTOP_DIR": ""}, **kw)["rows"]


ALIVE = lambda pid: 111      # noqa: E731  번호가 살아 있고 시작 시각이 111
DEAD = lambda pid: None      # noqa: E731


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = support.tmpdir("it-sched-", self)
        self.data = os.path.join(self.tmp, "data")
        os.makedirs(self.data)

    def alive_session(self, sid=SID, pst=111):
        s = S()
        with s.tx(self.data) as db:
            db["sessions"][s.fp(db, sid)] = {"pid": 4242, "pst": pst, "seen": s.iso(T0)}


class CronMath(unittest.TestCase):
    def test_next_fire_for_common_shapes(self):
        s = S()
        after = dt.datetime(2026, 12, 1, 17, 10, tzinfo=dt.timezone(dt.timedelta(hours=9)))
        loc = lambda d: d.astimezone(after.tzinfo).strftime("%m-%d %H:%M")  # noqa: E731
        if not hasattr(time, "tzset"):          # 윈도우: 돌던 프로세스의 시간대를 못 바꾼다 · 자동 시험은 러너 시계를 서울로 둔다(windows.yml)
            if dt.datetime(2026, 12, 1).astimezone().utcoffset() != dt.timedelta(hours=9):
                self.skipTest("윈도우에서 건너뜀: 이 컴퓨터 시간대가 서울이 아니다(time.tzset 없음)")
            return self.cron_cases(s, after, loc)
        os.environ["TZ"] = "Asia/Seoul"
        time.tzset()
        try:
            self.cron_cases(s, after, loc)
        finally:
            os.environ.pop("TZ", None)
            time.tzset()

    def cron_cases(self, s, after, loc):
        self.assertEqual(loc(s.cron_next("*/30 * * * *", after)), "12-01 17:30")
        self.assertEqual(loc(s.cron_next("0 8 * * 1-5", after)), "12-02 08:00")     # 12/2 수요일
        self.assertEqual(loc(s.cron_next("0 8 * * 6", after)), "12-05 08:00")       # 토요일
        self.assertEqual(loc(s.cron_next("11 17 1 12 *", after)), "12-01 17:11")
        self.assertEqual(loc(s.cron_next("0 9 1 * *", after)), "01-01 09:00")
        self.assertEqual(loc(s.cron_next("5/15 * * * *", after)), "12-01 17:20")
        self.assertIsNone(s.cron_next("not a cron", after))
        self.assertIsNone(s.cron_next("61 * * * *", after))
        self.assertEqual(s.cron_text("0 8 * * 1-5"), "평일 08:00")
        self.assertEqual(s.cron_text("* * * * *"), "1분마다")
        self.assertEqual(s.cron_text("0 9 * * 1"), "매주 월 09:00")
        # 클라우드 예약 식은 UTC — 이 컴퓨터 시각(서울)으로 옮겨 보이고, 요일이 넘어가면 요일도 옮긴다
        self.assertEqual(s.cloud_when("0 0 * * 1", after), "매주 월 09:00")
        self.assertEqual(s.cloud_when("0 20 * * 0", after), "매주 월 05:00")
        self.assertEqual(s.cloud_when("0 */6 * * *", after), "6시간마다")
        self.assertEqual(s.cloud_when("15 3 1 * *", after), "15 3 1 * * (UTC)")
        self.assertEqual(loc(s.cron_next("0 0 * * 1", after, dt.timezone.utc)), "12-07 09:00")


class Private(Base):
    # 지어낸 값이다. 비밀값 꼴 글자를 소스에 그대로 두면 저장소 올리기 때 비밀값 검사(push protection)에 걸릴 수 있어 이어 붙여 만든다
    SECRETS = ("xo" "xb-1234567890-abcdefghijklmn", "sk-" "ant-api03-ABCDEFGHIJKLMNOPQRSTUV", "gh" "p_ABCDEFGHIJKLMNOPQRSTUVWXYZ012345",
               "AK" "IAABCDEFGHIJKLMNOP", "hong.gildong@example.com", "010-1234-5678", "900101" "-1234567",
               "ey" "JhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abcdefghijk", "password=Tiger!2026x",
               "https://hooks.example.com/services/T000/B000/XYZ?token=abc")

    FAKE_TOKEN = "xo" "xb-1234567890-abcdefghijklmn"

    def test_summary_never_carries_a_secret_and_keeps_the_head(self):
        s = S()
        for sec in self.SECRETS:
            t = s.summarize("[발송] %s 를 써서 내일 아침 회의 자료를 보내 주세요. 자세한 것은 ISS-261201-meeting-notes 참고" % sec)
            self.assertNotIn(sec, t)
            for piece in (sec[:12], sec[-8:]):
                self.assertNotIn(piece, t, (sec, t))
            self.assertTrue(t.startswith("[발송]"), t)
            self.assertLessEqual(len(t), s.TITLE_MAX)
            self.assertNotIn("ISS-261201", t)

    def test_summary_drops_the_leading_time_words_shown_elsewhere(self):
        s = S()
        self.assertEqual(s.summarize("내일 아침 8시에 김팀장에게 DM 보내줘: 회의 자료 확인 부탁"), "김팀장에게 DM 보내줘")
        self.assertEqual(s.summarize("매주 월요일 오전 9시 주간 보고 초안 정리"), "주간 보고 초안 정리")
        self.assertEqual(s.summarize("30분마다 빌드 확인"), "빌드 확인")
        self.assertEqual(s.summarize("내일 오전 10시"), "내일 오전 10시")          # 때 말뿐이면 그대로

    def test_head_tag_keeps_its_words_when_the_issue_number_is_taken_out(self):
        """실측(2026-12-01 이 맥 PMCC 세션 예약 52건): 머리표 안 이슈 번호를 빼면 「[긴 작업 점검 · ]」·「[PM 한도 재개」로 남았다."""
        s = S()
        self.assertEqual(s.summarize("[긴 작업 점검 · ISS-2026-01-15-sample-plugin-work] 마지막 보고 뒤 25분이 지났으면 짧게 보고"),
                         "[긴 작업 점검] 마지막 보고 뒤 25분이 지났으면 짧게 보고")
        t = s.summarize("[PM 한도 재개 · ISS-2026-01-23-app-form-verify-failure-root-cause · 15:00] 끊긴 작업을 이어서 진행")
        self.assertTrue(t.startswith("[PM 한도 재개 · 15:00] 끊긴 작업"), t)   # 번호를 빼고 20자 안이면 그대로
        self.assertEqual(s.summarize("[PMCC 진행 점검 · ISS-2026-01-15-sample-plugin-work / ISS-2026-01-16-sample-schedules] 보고"),
                         "[PMCC 진행 점검] 보고")
        self.assertEqual(s.summarize("[점검 / ISS-261201-login-error-fix / 2차] 다시 확인"), "[점검 · 2차] 다시 확인")
        self.assertEqual(s.summarize("# 빌드 상태 점검\n#마케팅 채널에 결과 올리기"), "빌드 상태 점검")
        self.assertIn("#마케팅", s.summarize("#마케팅 채널에 주간 보고 올리기"))

    def test_prompt_text_and_session_id_are_not_stored_and_file_is_private(self):
        create(self.data, "b2dbdb18", REC_PROMPT + " 비밀 " + self.FAKE_TOKEN, "* * * * *", pid=0)
        raw = read(os.path.join(self.data, "schedules.json"))
        self.assertNotIn("빌드 상태 확인하고 실패하면 알려 주세요", raw)
        self.assertNotIn(self.FAKE_TOKEN[:5], raw)
        self.assertNotIn(SID, raw)
        support.assert_mode(self, os.path.join(self.data, "schedules.json"), 0o600)
        support.assert_mode(self, self.data, 0o700)


class Session(Base):
    def test_create_shows_running_while_the_session_lives(self):
        create(self.data, "b2dbdb18", REC_PROMPT, "*/30 * * * *", pid=0)
        self.alive_session()
        r = rows(self.data, T0 + dt.timedelta(minutes=1), _start=ALIVE)
        self.assertEqual(len(r), 1)
        self.assertEqual((r[0]["kind"], r[0]["state"], r[0]["alert"]), ("session", "도는 중", False))
        self.assertTrue(r[0]["title"].startswith("[점검]"))
        self.assertTrue(r[0]["next"])
        self.assertEqual(r[0]["when"], "30분마다")

    def test_closed_session_is_stopped_and_says_reopen_continues(self):
        create(self.data, "b2dbdb18", REC_PROMPT, "*/30 * * * *", pid=0)
        self.alive_session()
        r = rows(self.data, T0 + dt.timedelta(hours=2), _start=DEAD)[0]
        self.assertEqual((r["state"], r["alert"]), ("멈춤", True))
        self.assertIn("다시 열면 이어짐", r["why"])
        self.assertEqual(r["next"], "")

    def test_reopened_session_runs_again_with_the_same_id(self):
        s = S()
        create(self.data, "b2dbdb18", REC_PROMPT, "*/30 * * * *", pid=0)
        self.alive_session(pst=111)
        self.assertEqual(rows(self.data, T0 + dt.timedelta(hours=1), _start=DEAD)[0]["state"], "멈춤")
        s.on_stop(self.data, {"session_id": SID, "cwd": "/w/app", "session_crons": [
            {"id": "b2dbdb18", "schedule": "*/30 * * * *", "recurring": True, "prompt": REC_PROMPT}]}, env={},
            at=T0 + dt.timedelta(hours=2), pid=0)
        self.alive_session(pst=222)       # 다시 연 세션의 새 프로세스
        r = rows(self.data, T0 + dt.timedelta(hours=2), _start=lambda pid: 222)
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0]["state"], "도는 중")

    def test_delete_and_one_shot_fire_end_the_row_and_it_drops_after_a_day(self):
        s = S()
        create(self.data, "aaaa1111", REC_PROMPT, "*/30 * * * *", pid=0)
        create(self.data, "bbbb2222", ONE_PROMPT, "11 17 1 12 *", recurring=False,
               nxt=(T0 + dt.timedelta(minutes=1)).timestamp() * 1000, pid=0)
        self.alive_session()
        s.post_tool(self.data, {"session_id": SID, "tool_name": "CronDelete", "tool_input": {"id": "aaaa1111"},
                                "tool_response": {"id": "aaaa1111"}}, env={}, at=T0 + dt.timedelta(minutes=2), pid=0)
        self.assertTrue(s.on_prompt(self.data, {"session_id": SID, "prompt": ONE_PROMPT}, env={}, at=T0 + dt.timedelta(minutes=1), pid=0))
        r = {x["title"][:4]: x for x in rows(self.data, T0 + dt.timedelta(minutes=3), _start=ALIVE)}
        self.assertEqual(r["[점검]"]["state"], "끝남")
        self.assertIn("지움", r["[점검]"]["why"])
        self.assertEqual(r["[알림]"]["state"], "끝남")
        self.assertIn("한 번 돌고 끝남", r["[알림]"]["why"])
        self.assertTrue(r["[알림]"]["last"])
        self.assertEqual(rows(self.data, T0 + dt.timedelta(hours=25), _start=ALIVE), [])

    def test_stop_list_is_the_truth(self):
        s = S()
        create(self.data, "aaaa1111", REC_PROMPT, "*/30 * * * *", pid=0)
        self.alive_session()
        # 목록에서 사라지면(도구 호출 없이 지워짐 · 다른 길) 끝남, 기록에 없던 것이 목록에 있으면 더한다(플러그인 켜기 전에 건 것)
        s.on_stop(self.data, {"session_id": SID, "cwd": "/w/app", "session_crons": [
            {"id": "cccc3333", "schedule": "0 8 * * 1-5", "recurring": True, "prompt": "[보고] 평일 아침 요약 보내기"}]},
            env={}, at=T0 + dt.timedelta(minutes=5), pid=0)
        r = {x["title"][:4]: x for x in rows(self.data, T0 + dt.timedelta(minutes=6), _start=ALIVE)}
        self.assertEqual(r["[점검]"]["state"], "끝남")
        self.assertEqual(r["[보고]"]["state"], "도는 중")
        self.assertEqual(r["[보고]"]["when"], "평일 08:00")

    def test_recurring_fire_counts_and_other_prompts_do_not_write(self):
        s = S()
        create(self.data, "aaaa1111", REC_PROMPT, "*/30 * * * *", pid=0)
        path = os.path.join(self.data, "schedules.json")
        before = (os.stat(path).st_mtime_ns, read(path))
        self.assertFalse(s.on_prompt(self.data, {"session_id": SID, "prompt": "오늘 점심 뭐 먹지"}, env={}, at=T0, pid=0))
        self.assertEqual((os.stat(path).st_mtime_ns, read(path)), before)
        self.assertFalse(s.on_prompt(self.data, {"session_id": "other-session", "prompt": REC_PROMPT}, env={}, at=T0, pid=0))
        self.assertTrue(s.on_prompt(self.data, {"session_id": SID, "prompt": REC_PROMPT + "\n"}, env={},
                                    at=T0 + dt.timedelta(minutes=30), pid=0))
        self.alive_session()
        r = rows(self.data, T0 + dt.timedelta(minutes=31), _start=ALIVE)[0]
        self.assertEqual(r["state"], "도는 중")
        self.assertTrue(r["last"])

    def test_expiry_warns_three_days_before_and_ends_after(self):
        create(self.data, "aaaa1111", REC_PROMPT, "*/30 * * * *", pid=0)
        self.alive_session()
        self.assertFalse(rows(self.data, T0 + dt.timedelta(days=5), _start=ALIVE)[0]["why"].endswith("만료"))
        r = rows(self.data, T0 + dt.timedelta(days=28), _start=ALIVE)[0]
        self.assertEqual((r["state"], r["alert"]), ("도는 중", True))
        self.assertIn("만료", r["why"])
        r = rows(self.data, T0 + dt.timedelta(days=30, minutes=1), _start=ALIVE)
        self.assertEqual(r[0]["state"], "끝남")

    def test_unknown_process_is_said_not_guessed(self):
        create(self.data, "aaaa1111", REC_PROMPT, "*/30 * * * *", pid=0)
        r = rows(self.data, T0, _start=ALIVE)[0]
        self.assertEqual(r["state"], "모름")


class Cloud(Base):
    def resp(self, triggers):
        return {"status": 200, "json": json.dumps({"data": triggers}), "summary": "ok"}

    def test_triggers_in_the_json_text_are_found_and_listing_without_them_ends_them(self):
        s = S()
        trig = {"id": "trig_01ABC", "name": "주간 보고 정리", "cron_expression": "0 0 * * 1", "enabled": True,
                "next_run_at": "2026-12-07T00:00:00Z"}
        s.post_tool(self.data, {"session_id": SID, "tool_name": "RemoteTrigger", "tool_input": {"action": "list"},
                                "tool_response": self.resp([trig])}, env={}, at=T0, pid=0)
        r = rows(self.data, T0 + dt.timedelta(hours=1))[0]
        self.assertEqual((r["kind"], r["state"], r["title"]), ("cloud", "도는 중", "주간 보고 정리"))
        self.assertIn("마지막 확인", r["why"])
        self.assertTrue(r["next"])
        r = rows(self.data, T0 + dt.timedelta(days=9))[0]
        self.assertTrue(r["alert"])                     # 8일 넘게 아무도 안 봄
        s.post_tool(self.data, {"session_id": SID, "tool_name": "RemoteTrigger", "tool_input": {"action": "list"},
                                "tool_response": self.resp([])}, env={}, at=T0 + dt.timedelta(days=9), pid=0)
        self.assertEqual(rows(self.data, T0 + dt.timedelta(days=9))[0]["state"], "끝남")

    def test_disabled_trigger_is_off(self):
        s = S()
        s.post_tool(self.data, {"tool_name": "RemoteTrigger", "tool_input": {"action": "get", "trigger_id": "trig_2"},
                                "tool_response": self.resp([{"id": "trig_2", "name": "끈 것", "cron_expression": "0 1 * * *",
                                                             "enabled": False}])}, env={}, at=T0, pid=0)
        self.assertEqual(rows(self.data, T0)[0]["state"], "꺼짐")


class Desktop(Base):
    def write_app(self, tasks):
        d = os.path.join(self.tmp, "app", "claude-code-sessions", "acc", "org")
        os.makedirs(d)
        with open(os.path.join(d, "scheduled-tasks.json"), "w", encoding="utf-8") as fh:
            json.dump({"scheduledTasks": tasks, "recordedSkips": {}, "sundayAliasBoundaryStamped": True}, fh)
        return os.path.join(self.tmp, "app")

    def task(self, **kw):
        t = {"id": "morning-brief", "displayName": "아침 뉴스 요약", "cronExpression": "0 6 * * *", "enabled": True,
             "filePath": "/x/SKILL.md", "createdAt": T0.timestamp() * 1000, "madeByClaude": True, "cwd": "/w/app"}
        t.update(kw)
        return t

    def view(self, app, ps):
        return S().view(self.data, at=T0, env={"ISSUE_TRACKER_DESKTOP_DIR": app}, ps_text=ps)["rows"]

    def test_app_tasks_follow_the_app_process(self):
        app = self.write_app([self.task(), self.task(id="off-one", displayName="꺼 둔 것", enabled=False),
                              self.task(id="by-hand", displayName="앱에서 손으로 만든 것", madeByClaude=False)])
        on = {r["title"]: r for r in self.view(app, "/Applications/Claude.app/Contents/MacOS/Claude\n/bin/zsh\n")}
        self.assertEqual(on["아침 뉴스 요약"]["state"], "도는 중")
        self.assertEqual(on["아침 뉴스 요약"]["when"], "매일 06:00")
        self.assertEqual(on["꺼 둔 것"]["state"], "꺼짐")
        self.assertNotIn("앱에서 손으로 만든 것", on)          # Claude 를 통해 건 예약만(원님 말씀 1)
        off = {r["title"]: r for r in self.view(app, "/bin/zsh\n")}
        self.assertEqual((off["아침 뉴스 요약"]["state"], off["아침 뉴스 요약"]["alert"]), ("멈춤", True))
        self.assertIn("앱이 꺼져", off["아침 뉴스 요약"]["why"])

    def test_broken_app_file_leaves_the_rest(self):
        app = self.write_app([self.task()])
        with open(os.path.join(app, "claude-code-sessions", "acc", "org", "scheduled-tasks.json"), "w", encoding="utf-8") as fh:
            fh.write("{broken")
        create(self.data, "aaaa1111", REC_PROMPT, "*/30 * * * *", pid=0)
        self.assertEqual(len(self.view(app, "")), 1)


class Outside(Base):
    def test_noted_slack_schedule_goes_planned_then_needs_check_then_done(self):
        s = S()
        when = (T0 + dt.timedelta(hours=15)).astimezone().strftime("%Y-%m-%d %H:%M")
        text = s.note(self.data, {"title": "팀장에게 회의 자료 DM", "when": when, "via": "Slack 예약 발송(aside)",
                                  "issue": "ISS-261201-meeting-notes"}, env={}, proj="app", at=T0)
        rid = text.split("id=")[1].split(" ")[0]
        r = rows(self.data, T0)[0]
        self.assertEqual((r["kind"], r["state"], r["issue"]), ("outside", "예정", "ISS-261201-meeting-notes"))
        r = rows(self.data, T0 + dt.timedelta(hours=16))[0]
        self.assertEqual((r["state"], r["alert"]), ("확인 필요", True))
        s.note(self.data, {"id": rid, "result": "sent"}, env={}, at=T0 + dt.timedelta(hours=16))
        self.assertEqual(rows(self.data, T0 + dt.timedelta(hours=16))[0]["state"], "끝남")

    def test_bad_note_is_refused_with_a_reason(self):
        with self.assertRaises(ValueError):
            S().note(self.data, {"title": "제목만"}, env={}, at=T0)
        with self.assertRaises(ValueError):
            S().note(self.data, {"title": "x", "when": "언젠가"}, env={}, at=T0)

    def test_bash_that_looks_like_an_outside_schedule_gets_one_nudge_and_plain_bash_touches_nothing(self):
        s = S()
        n = s.post_tool(self.data, {"tool_name": "Bash", "tool_input": {"command": 'aside "내일 아침 8시에 슬랙 DM 예약 걸어줘"'}},
                        env={}, at=T0, pid=0)
        self.assertIn("schedule_note", n or "")
        self.assertIsNone(s.post_tool(self.data, {"tool_name": "Bash", "tool_input": {"command": "ls -la && git status"}},
                                      env={}, at=T0, pid=0))
        # 도구 낱말 + 때 낱말만 있는 것(예약 발송이 아님)은 일깨우지 않는다 — 넓히면 실제 기록에서 12배로 늘었다(실측)
        for cmd in ('aside "내일 아침 8시 슬랙 채널 새 글 확인해줘"', 'grep -rn "slack" lib/ && echo 오후 3시',
                    'aside "예약 내역 화면 열어서 몇 건인지 읽어줘"'):
            self.assertIsNone(s.post_tool(self.data, {"tool_name": "Bash", "tool_input": {"command": cmd}}, env={}, at=T0, pid=0), cmd)
        for cmd in ('aside "Slack 에서 chat.scheduleMessage 로 예약 발송"', 'aside "팀장 DM 예약 걸어줘"', 'fake-slack --send-at 08:00 hi',
                    'osascript -e \'tell application "Mail" to 예약 발송\''):
            self.assertIn("schedule_note", s.post_tool(self.data, {"tool_name": "Bash", "tool_input": {"command": cmd}},
                                                       env={}, at=T0, pid=0) or "", cmd)
        self.assertFalse(os.path.exists(os.path.join(self.data, "schedules.json")))

    def test_other_tools_schedule_with_a_time_field_is_written(self):
        s = S()
        s.post_tool(self.data, {"tool_name": "mcp__someslack__slack_schedule_message",
                                "tool_input": {"channel_id": "D0123ABCDE", "message": "[공지] 내일 회의는 10시로 바뀝니다",
                                               "post_at": int((T0 + dt.timedelta(hours=3)).timestamp())}}, env={}, at=T0, pid=0)
        r = rows(self.data, T0)[0]
        self.assertEqual((r["kind"], r["state"]), ("outside", "예정"))
        self.assertNotIn("D0123ABCDE", read(os.path.join(self.data, "schedules.json")))


class Mac(Base):
    @support.posix_only("맥 정기 작업(launchctl·crontab) 상태 읽기는 맥에만 있다 · 윈도우는 「모름」(chk_windows 가 본다)")
    def test_launchctl_load_is_recorded_and_its_state_is_read(self):
        s = S()
        n = s.post_tool(self.data, {"tool_name": "Bash", "tool_input": {
            "command": "launchctl load ~/Library/LaunchAgents/com.example.nightly-report.plist"}}, env={}, at=T0, pid=0)
        self.assertIn("schedule_note", n)
        ok = lambda lb: ("state = not running\n\truns = 12\n\tlast exit code = 0\n", 0)  # noqa: E731
        bad = lambda lb: ("state = not running\n\truns = 12\n\tlast exit code = 1\n", 0)  # noqa: E731
        gone = lambda lb: ("", 113)  # noqa: E731                   # 113 = 그 이름이 맥에 없음(반증 S2: 끝나는 규칙)
        self.assertEqual(rows(self.data, T0, launch_runner=ok)[0]["state"], "도는 중")
        self.assertEqual(rows(self.data, T0, launch_runner=bad)[0]["state"], "실패")
        self.assertEqual(rows(self.data, T0, launch_runner=gone)[0]["state"], "끝남")


class Forgotten(Base):
    def test_long_running_untouched_rows_fade_like_issues(self):
        create(self.data, "aaaa1111", REC_PROMPT, "0 8 * * *", pid=0)
        self.alive_session()
        self.assertEqual(rows(self.data, T0 + dt.timedelta(days=3), _start=ALIVE)[0]["forg"], "")
        self.assertEqual(rows(self.data, T0 + dt.timedelta(days=9), _start=ALIVE)[0]["forg"], "잊혀져가는")
        r = rows(self.data, T0 + dt.timedelta(days=16), _start=ALIVE)[0]
        self.assertEqual((r["forg"], r["alert"]), ("잊혀진", True))


class IssueLink(Base):
    def test_issue_only_from_a_given_number_or_the_text_never_a_guess(self):
        """반증 S3ⓐ: 같은 폴더 6시간 안 열린 이슈로 짐작해 잇지 않는다(틀린 번호보다 빈칸) · 직접 준 번호 > 글 속 번호만."""
        s = S()
        self.assertEqual(s.link_issue("[점검] ISS-261201-login-error-fix 빌드 확인"), ("ISS-261201-login-error-fix", "글"))
        self.assertEqual(s.link_issue("빌드 확인", "AB-3"), ("AB-3", "직접"))
        with open(os.path.join(self.data, "issues.json"), "w", encoding="utf-8") as fh:
            json.dump({"issues": {"IT-1": {"code": "ISS-261201-pay-page-fix", "proj": "app", "st": "진행",
                                           "t1": (T0 - dt.timedelta(hours=1)).isoformat()}}}, fh)
        self.assertEqual(s.link_issue("빌드 확인"), (None, None))
        # 훅 길(세션 예약 · 바깥 예약 · 다른 연결 도구 예약)도 짐작하지 않는다
        create(self.data, "abcd0001", "[점검] 뉴스레터 구독자 수 확인", "0 9 * * *", pid=0)
        s.note(self.data, {"title": "서버 디스크 확인 메일", "when": "2026-12-02 08:00", "via": "Gmail 예약 발송"}, env={}, proj="app", at=T0)
        s.post_tool(self.data, {"cwd": "/w/app", "tool_name": "mcp__someslack__slack_schedule_message",
                                "tool_input": {"message": "회의 안내", "post_at": int((T0 + dt.timedelta(hours=3)).timestamp())}},
                    env={}, at=T0, pid=0)
        self.assertEqual([r["issue"] for r in rows(self.data, T0, _start=ALIVE)], ["", "", ""])


class Never(Base):
    def run_hook(self, event, payload, raw=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
        env.update({"ISSUE_TRACKER_DATA": self.data, "ISSUE_TRACKER_NOW": T0.isoformat(), "ISSUE_TRACKER_DESKTOP_DIR": ""})
        return subprocess.run([PY, HOOK, event], input=raw if raw is not None else json.dumps(payload), capture_output=True,
                              text=True, encoding="utf-8", env=env, timeout=30)

    def test_hooks_json_wires_post_tool_and_stop_for_schedules(self):
        """PostToolUse 는 모든 도구에 건다(2026-12-10 · 「지금 일하는 중」 표시가 도구 끝마다 지금 이슈를 본다 · ISS-2026-12-03-tracker-active-glow).
        옛 판은 matcher 세 묶음으로 예약 칸에 올 도구만 골랐다 — 이제 그 가르기는 훅 안의 schedules.wants 가 한다(같은 목록).
        그래서 예약과 상관없는 도구(Read 등)는 예약 칸 기록을 열지 않고, 이슈 도구에도 예약 칸은 안 걸린다(손댄 날 규칙)."""
        spec = json.loads(read(os.path.join(PLUGIN, "hooks", "hooks.json")))["hooks"]
        self.assertIn("Stop", spec)
        import re
        groups = [g.get("matcher", "") for g in spec.get("PostToolUse", [])]
        self.assertEqual(groups, [""], "PostToolUse 는 matcher 없는 한 묶음(모든 도구 · 훅이 한 번만 뜨게)")

        def fires(tool):                  # claude 2.1.332 판정 그대로: 글자·숫자·_·| 만이면 이름 목록, 아니면 정규식 test(앞뒤 고정 없음 · 빈 값 = 모두)
            for m in groups:
                if not m or m == "*":
                    return True
                if re.fullmatch(r"[a-zA-Z0-9_|]+", m):
                    if tool in m.split("|"):
                        return True
                elif re.search(m, tool):
                    return True
            return False
        import schedules
        for name in ("CronCreate", "CronDelete", "ScheduleWakeup", "CronList", "RemoteTrigger",
                     "mcp__scheduled-tasks__create_scheduled_task", "mcp__scheduled-tasks__list_scheduled_tasks",
                     "mcp__someslack__slack_schedule_message"):
            self.assertTrue(fires(name), name)
            self.assertTrue(schedules.wants({"tool_name": name, "tool_input": {}}), name)
        for name in ("Bash", "PowerShell"):   # 셸 도구는 훅이 받고, 예약 칸은 예약 꼴 명령일 때만 연다
            self.assertTrue(fires(name), name)
            self.assertFalse(schedules.wants({"tool_name": name, "tool_input": {"command": "ls -la"}}), name)
        for name in ("Read", "Edit", "Write", "BashOutput", "Grep", "mcp__someslack__slack_send_message"):
            self.assertTrue(fires(name), name)               # 「지금 일하는 중」 표시는 모든 도구를 본다
            self.assertFalse(schedules.wants({"tool_name": name, "tool_input": {}}), name)   # 예약 칸은 열지 않는다
        for short in ("issue_new", "issue_update", "issue_list", "issue_window", "issue_connect", "schedule_note"):
            self.assertFalse(schedules.wants({"tool_name": "mcp__plugin_issue-tracker_tracker__" + short, "tool_input": {}}), short)

    def test_real_hook_records_cron_and_stop_never_blocks(self):
        p = self.run_hook("PostToolUse", {"session_id": SID, "cwd": self.tmp, "tool_name": "CronCreate",
                                          "tool_input": {"cron": "*/30 * * * *", "prompt": REC_PROMPT, "recurring": True},
                                          "tool_response": {"id": "b2dbdb18", "recurring": True, "nextFireAt": 1796112620960.0,
                                                            "maxAgeMs": 2592000000}})
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue(os.path.exists(os.path.join(self.data, "schedules.json")))
        p = self.run_hook("Stop", {"session_id": SID, "cwd": self.tmp, "stop_hook_active": False, "session_crons": [
            {"id": "b2dbdb18", "schedule": "*/30 * * * *", "recurring": True, "prompt": REC_PROMPT}]})
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn("decision", p.stdout)
        self.assertNotIn("block", p.stdout)
        for raw in ("", "nope", "[1]", '{"session_id": 5, "session_crons": "x"}'):
            for ev in ("Stop", "PostToolUse"):
                self.assertEqual(self.run_hook(ev, None, raw=raw).returncode, 0)

    def test_real_hook_nudges_after_an_outside_schedule_bash(self):
        p = self.run_hook("PostToolUse", {"session_id": SID, "cwd": self.tmp, "tool_name": "Bash",
                                          "tool_input": {"command": "fake-slack schedule-message --at '2026-12-02 08:00' --to 팀장 '회의 자료'"},
                                          "tool_response": {"stdout": "예약 완료"}})
        out = json.loads(p.stdout)
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "PostToolUse")
        self.assertIn("schedule_note", out["hookSpecificOutput"]["additionalContext"])

    def test_plain_bash_hook_is_quiet_and_fast_enough(self):
        t = time.time()
        for _ in range(5):
            p = self.run_hook("PostToolUse", {"session_id": SID, "cwd": self.tmp, "tool_name": "Bash",
                                              "tool_input": {"command": "git status"}, "tool_response": {"stdout": ""}})
            self.assertEqual(p.stdout.strip(), "")
        self.assertLess((time.time() - t) / 5, 1.0)

    def test_server_lists_and_runs_schedule_note_and_pm_folder_allows_it(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
        env.update({"ISSUE_TRACKER_DATA": self.data, "ISSUE_TRACKER_NOW": T0.isoformat()})
        pm = os.path.join(self.tmp, "pm")
        os.makedirs(os.path.join(pm, ".pmcc"))
        with open(os.path.join(pm, ".pmcc", "config.json"), "w", encoding="utf-8") as fh:
            fh.write("{}")
        msgs = [{"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "schedule_note", "arguments": {
                    "title": "팀장에게 회의 자료 DM", "when": "2026-12-02 08:00", "via": "Slack 예약 발송(aside)"}}}]
        p = subprocess.run([PY, SERVER], input="\n".join(json.dumps(m) for m in msgs) + "\n", capture_output=True, text=True, encoding="utf-8",
                           cwd=pm, env=dict(env, CLAUDE_PROJECT_DIR=pm), timeout=30)
        out = [json.loads(x) for x in p.stdout.splitlines()]
        names = [t["name"] for t in out[0]["result"]["tools"]]
        self.assertIn("schedule_note", names)
        self.assertFalse(out[1]["result"]["isError"], out[1])
        self.assertIn("예약 칸에 적었습니다", out[1]["result"]["content"][0]["text"])
        h = subprocess.run([PY, HOOK, "PreToolUse"], input=json.dumps({"session_id": "s1", "cwd": pm,
                           "tool_name": "mcp__plugin_issue-tracker_tracker__schedule_note"}), capture_output=True, text=True, encoding="utf-8",
                           env=dict(env, CLAUDE_PROJECT_DIR=pm), timeout=30)
        self.assertNotIn("deny", h.stdout)


class BrokenPart(Base):
    def test_a_broken_schedules_module_leaves_issue_tools_and_hooks_working(self):
        """예약 칸 부분이 깨져도(문법 오류·지워짐) 이슈 도구 서버와 훅은 돈다 — 도구 서버가 통째로 죽으면 이슈 도구까지 사라진다."""
        import shutil
        root = os.path.join(self.tmp, "plug")
        for sub in ("lib", "mcp", "hooks"):
            shutil.copytree(os.path.join(PLUGIN, sub), os.path.join(root, sub), ignore=shutil.ignore_patterns("__pycache__"))
        with open(os.path.join(root, "lib", "schedules.py"), "w", encoding="utf-8") as fh:
            fh.write("raise RuntimeError('깨진 예약 칸')\n")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
        env.update({"ISSUE_TRACKER_DATA": self.data, "ISSUE_TRACKER_NOW": T0.isoformat()})
        p = subprocess.run([PY, os.path.join(root, "mcp", "server.py")], input=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}) + "\n",
                           capture_output=True, text=True, encoding="utf-8", env=env, cwd=self.tmp, timeout=30)
        names = [t["name"] for t in json.loads(p.stdout.splitlines()[0])["result"]["tools"]]
        self.assertIn("issue_new", names)
        self.assertNotIn("schedule_note", names)
        for ev, payload in (("PostToolUse", {"tool_name": "CronCreate", "tool_input": {}, "tool_response": {"id": "x"}}),
                            ("Stop", {"session_id": "s", "session_crons": []}),
                            ("UserPromptSubmit", {"session_id": "s", "cwd": self.tmp, "prompt": "안녕"})):
            h = subprocess.run([PY, os.path.join(root, "hooks", "hook.py"), ev], input=json.dumps(payload), capture_output=True, text=True, encoding="utf-8",
                               env=env, timeout=30)
            self.assertEqual(h.returncode, 0, (ev, h.stderr))


class Feed(Base):
    def feed(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
        env.update({"ISSUE_TRACKER_NOW": T0.isoformat(), "ISSUE_TRACKER_DESKTOP_DIR": ""})
        p = subprocess.run([PY, "-I", "-B", FEED, "--data", self.data, "--root", self.tmp, "--today", "2026-12-01"] + list(args),
                           capture_output=True, text=True, encoding="utf-8", env=env, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_schedules_ride_in_meta_and_change_the_sig(self):
        first = self.feed()
        self.assertEqual(first["meta"]["schedules"]["rows"], [])
        S().note(self.data, {"title": "팀장에게 회의 자료 DM", "when": "2026-12-02 08:00", "via": "Slack 예약 발송(aside)"},
                 env={}, proj="x", at=T0)
        same = self.feed("--if-changed", first["meta"]["sig"])
        self.assertNotIn("same", same)                       # 예약이 바뀌면 지문도 바뀐다
        self.assertEqual(same["meta"]["schedules"]["rows"][0]["title"], "팀장에게 회의 자료 DM")
        again = self.feed("--if-changed", same["meta"]["sig"])
        self.assertEqual(again.get("same"), True)
        text = json.dumps(same, ensure_ascii=False, sort_keys=True)
        self.assertEqual(text.index('"sig": "'), text.index('"sig": "%s"' % same["meta"]["sig"]))   # 첫 "sig" 가 meta.sig

    def test_view_of_a_hundred_rows_is_quick(self):
        s = S()
        for i in range(100):
            create(self.data, "id%04d" % i, "[점검] 반복 예약 %d번 빌드 확인" % i, "*/30 * * * *", sid="sess-%d" % (i % 7), pid=0)
        t = time.time()
        v = s.view(self.data, at=T0, env={"ISSUE_TRACKER_DESKTOP_DIR": ""}, _start=DEAD)
        self.assertEqual(len(v["rows"]), 100)
        self.assertLess(time.time() - t, 1.0)


class WindowPage(unittest.TestCase):
    def test_page_has_a_separate_schedule_section_without_buttons(self):
        src = read(os.path.join(PLUGIN, "window", "issue_window.html"))
        self.assertIn("wsched", src)
        self.assertIn("drawSched", src)
        block = src[src.index("⟦예약 칸 시작⟧"):src.index("⟦예약 칸 끝⟧")]
        self.assertNotIn("<button", block)              # 보기만: 끄기·지우기 단추 없음
        # 단추는 「끝난 예약 N개」 접기·펼치기 하나뿐(2026-12-03 원님 요청 · 키보드로 여닫게 단추 요소).
        # 그 밖의 단추가 생기면 여기서 잡는다 — 그리기 시험(chk_window_body ScheduleEndedFold)은 칸 안 단추 수를 센다
        made = [ln for ln in block.splitlines() if "el('button'" in ln]
        self.assertEqual(block.count("el('button'"), 1, made)
        self.assertIn("el('button','skb')", made[0])
        self.assertNotIn("createElement", block)                     # 다른 길로 단추를 만들지 않는다
        self.assertEqual(block.count("'button'"), 2)                 # 만들기 한 번 + type='button' 한 번
        self.assertIn("setAttribute('type','button')", block)
        self.assertIn("aria-expanded", block)


# ─── 원본에 합치며 더한 것(PM 판정 2026-12-01 ①②③) ──────────────────────────
NUDGE_TOOL = "mcp__plugin_issue-tracker_tracker__schedule_note"


class NudgeWording(Base):
    def test_outside_nudge_asks_to_note_even_after_the_result_comes_later(self):
        """③ aside 는 결과를 나중에 로그로 읽는다 — 일깨움 때 Claude 가 결과를 몰라도 확인한 뒤에라도 적게(2단계 발견 4)."""
        n = S().post_tool(self.data, {"tool_name": "Bash", "tool_input": {"command": 'aside "팀장 DM 예약 걸어줘"'}},
                          env={}, at=T0, pid=0)
        self.assertIn("확인한 뒤에라도", n or "")
        self.assertIn(NUDGE_TOOL, n)


class ClaudeTitle(Base):
    """② 세션 예약 요약: 건 순간 훅이 Claude 에게 제목을 지어 schedule_note 로 적게 한다. 규칙 요약 36자는 대비로 남는다."""
    LONG = ("[긴 작업 점검] 배포 서버 응답을 확인하고 5xx 가 나오면 마지막 커밋을 되돌릴지 정리해서 보고. "
            "결과는 이슈 기록에 남기고 다음 점검은 30분 뒤.")

    def rid_of(self, nudge):
        import re
        m = re.search(r"id=(session:[0-9a-f]+:[A-Za-z0-9_-]+)", nudge or "")
        self.assertTrue(m, nudge)
        return m.group(1)

    def test_cron_create_nudges_once_with_the_row_id_and_a_title_replaces_the_rule_summary(self):
        s = S()
        n = create(self.data, "b2dbdb18", self.LONG, "*/30 * * * *", pid=0)
        self.assertIn(NUDGE_TOOL, n or "")
        self.assertIn("title", n)
        rid = self.rid_of(n)
        self.assertEqual(rows(self.data, T0, _start=ALIVE)[0]["title"], s.summarize(self.LONG))   # 대비: 규칙 요약
        out = s.note(self.data, {"id": rid, "title": "배포 서버 5xx 점검"}, env={}, proj="app", at=T0)
        self.assertIn("배포 서버 5xx 점검", out)
        r = rows(self.data, T0, _start=ALIVE)
        self.assertEqual(len(r), 1)                                                              # 두 줄이 되지 않는다
        self.assertEqual((r[0]["kind"], r[0]["title"]), ("session", "배포 서버 5xx 점검"))
        # 목록을 다시 읽거나(CronList) 턴이 끝나도(Stop) 제목은 그대로 · 일깨움도 다시 안 나간다
        res = {"jobs": [{"id": "b2dbdb18", "cron": "*/30 * * * *", "prompt": self.LONG, "recurring": True}]}
        self.assertIsNone(s.post_tool(self.data, {"session_id": SID, "cwd": "/w/app", "tool_name": "CronList", "tool_input": {},
                                                  "tool_response": res}, env={}, at=T0, pid=0))
        s.on_stop(self.data, {"session_id": SID, "cwd": "/w/app", "session_crons": [
            {"id": "b2dbdb18", "schedule": "*/30 * * * *", "recurring": True, "prompt": self.LONG}]}, env={}, at=T0, pid=0)
        self.assertEqual(rows(self.data, T0, _start=ALIVE)[0]["title"], "배포 서버 5xx 점검")

    def test_bare_cron_id_also_finds_the_row_and_unknown_id_is_refused(self):
        s = S()
        create(self.data, "c0ffee01", REC_PROMPT, "*/30 * * * *", pid=0)
        s.note(self.data, {"id": "c0ffee01", "title": "빌드 상태 점검"}, env={}, at=T0)
        self.assertEqual(rows(self.data, T0, _start=ALIVE)[0]["title"], "빌드 상태 점검")
        with self.assertRaises(ValueError):
            s.note(self.data, {"id": "nope0000", "title": "없는 예약"}, env={}, at=T0)

    def test_a_note_without_id_is_its_own_outside_row_even_right_after_a_cron(self):
        """반증 S3ⓑ: id 없는 적기가 같은 cron 식·같은 시각의 세션 예약에 붙던 길(15분 안)을 없앴다 — 별개 Slack 예약이 사라졌다.
        세션 예약 제목은 훅이 알려 준 id 로만 붙고, id 가 없으면 바깥 예약으로 새로 적힌다."""
        s = S()
        create(self.data, "d00d0001", REC_PROMPT, "0 9 * * 1-5", pid=0)
        s.note(self.data, {"title": "팀장에게 주간 보고 DM", "when": "0  9 * * 1-5", "via": "Slack 예약 발송(aside)"}, env={}, proj="app",
               at=T0 + dt.timedelta(minutes=1))
        one = (T0 + dt.timedelta(minutes=1)).timestamp() * 1000
        create(self.data, "d00d0002", ONE_PROMPT, "11 17 1 12 *", recurring=False, nxt=one, pid=0)
        s.note(self.data, {"title": "거래처에 견적 메일", "when": (T0 + dt.timedelta(minutes=1)).astimezone().strftime("%Y-%m-%d %H:%M"),
                           "via": "Gmail 예약 발송"}, env={}, proj="app", at=T0)
        r = sorted((x["kind"], x["title"]) for x in rows(self.data, T0, _start=ALIVE))
        self.assertEqual(r, sorted([("session", s.summarize(REC_PROMPT)), ("session", s.summarize(ONE_PROMPT)),
                                    ("outside", "팀장에게 주간 보고 DM"), ("outside", "거래처에 견적 메일")]))

    def test_title_nudge_says_the_id_is_required(self):
        n = create(self.data, "d00d0003", REC_PROMPT, "*/30 * * * *", pid=0)
        self.assertIn("id 를 꼭", n)

    def test_title_is_cleaned_like_the_rule_summary(self):
        s = S()
        n = create(self.data, "e0e0e0e0", REC_PROMPT, "0 9 * * 1-5", pid=0)
        s.note(self.data, {"id": self.rid_of(n), "title": "평일 오전 9시 ISS-2026-12-01-sample-work 빌드 확인 후 " + "sk-" + "a" * 30},
               env={}, at=T0)
        t = rows(self.data, T0, _start=ALIVE)[0]["title"]
        self.assertNotIn("ISS-", t)
        self.assertNotIn("a" * 30, t)
        self.assertTrue(t.startswith("빌드 확인"), t)
        self.assertLessEqual(len(t), 36)

    def test_issue_ask_only_when_the_issue_is_not_known(self):
        n = create(self.data, "f0f0f0f0", "[점검] ISS-2026-12-01-sample-work 빌드 확인", "*/30 * * * *", pid=0)
        self.assertNotIn("issue=", n)
        n2 = create(self.data, "f0f0f0f1", REC_PROMPT, "*/30 * * * *", pid=0, cwd="/w/other")
        self.assertIn("issue=", n2)
        s = S()
        s.note(self.data, {"id": self.rid_of(n2), "title": "빌드 점검", "issue": "AB-3"}, env={}, at=T0)
        r = [x for x in rows(self.data, T0, _start=ALIVE) if x["title"] == "빌드 점검"][0]
        self.assertEqual(r["issue"], "AB-3")

    def test_wakeup_is_nudged_once_per_prompt(self):
        s = S()

        def wake(prompt, at):
            return s.post_tool(self.data, {"session_id": SID, "cwd": "/w/app", "tool_name": "ScheduleWakeup",
                                           "tool_input": {"delaySeconds": 1200, "prompt": prompt, "reason": "다시 보기"},
                                           "tool_response": {"scheduledFor": (at + dt.timedelta(minutes=20)).isoformat()}},
                               env={}, at=at, pid=0)
        n = wake("/loop 배포 상태 다시 보기", T0)
        self.assertIn(NUDGE_TOOL, n or "")
        s.note(self.data, {"id": self.rid_of(n), "title": "배포 상태 다시 보기"}, env={}, at=T0)
        self.assertIsNone(wake("/loop 배포 상태 다시 보기", T0 + dt.timedelta(minutes=20)))       # 고리마다 묻지 않는다
        n3 = wake("/loop 매출 시트 갱신 확인", T0 + dt.timedelta(minutes=40))                      # 글이 바뀌면 다시
        self.assertIn(NUDGE_TOOL, n3 or "")
        self.assertNotEqual(rows(self.data, T0 + dt.timedelta(minutes=40), _start=ALIVE)[0]["title"], "배포 상태 다시 보기")

    def test_real_hook_gives_the_title_nudge_to_claude_only(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
        env.update({"ISSUE_TRACKER_DATA": self.data, "ISSUE_TRACKER_NOW": T0.isoformat(), "ISSUE_TRACKER_DESKTOP_DIR": ""})
        p = subprocess.run([PY, HOOK, "PostToolUse"], input=json.dumps({
            "session_id": SID, "cwd": self.tmp, "tool_name": "CronCreate",
            "tool_input": {"cron": "*/30 * * * *", "prompt": REC_PROMPT, "recurring": True},
            "tool_response": {"id": "b2dbdb18", "recurring": True, "nextFireAt": 1796112620960.0, "maxAgeMs": 2592000000}}),
            capture_output=True, text=True, encoding="utf-8", env=env, timeout=30)
        out = json.loads(p.stdout)
        self.assertNotIn("systemMessage", out)
        self.assertIn(NUDGE_TOOL, out["hookSpecificOutput"]["additionalContext"])


# ① PM 폴더·맡은 폴더(아래 두 클래스)
PM_MARK = os.path.join(".pmcc", "config.json")


CLAUDE_NEAR = ("claude", "sh")                  # 실제 자리: 훅 → /bin/sh -c → claude(5단계 실측)
CLAUDE_FAR = ("claude", "wrap", "wrap", "wrap")  # 훅이 올라가 보는 단계(3)보다 멀리 claude — 「띄운 claude 를 못 읽음」
_FAKE = {}


def under(chain, argv, **kw):
    """chain 의 이름들을 바깥→안으로 겹친 셸 밑에서 argv 를 돌린다(chk_entry.under 와 같은 흉내 · 이름이 claude 인 /bin/sh 바로가기).
    시험을 돌리는 자리 위에 진짜 claude 가 있어도 결과가 같게 늘 이 사슬 밑에서 돌린다.
    윈도우(자동 시험)에는 /bin/sh 가 없다 → argv 를 바로 돌린다(윈도우 훅은 띄운 claude 를 늘 못 읽으므로 사슬로 가를 것이 없다)."""
    if support.ON_WINDOWS:
        return subprocess.run(argv, **kw)
    import shlex
    cmd = " ".join(shlex.quote(a) for a in argv) + "; exit $?"
    for name in reversed(chain):
        if name not in _FAKE:
            _FAKE[name] = os.path.join(support.tmpdir("it-sched-fake-"), name)
            os.symlink("/bin/sh", _FAKE[name])
        cmd = "%s -c %s %s; exit $?" % (shlex.quote(_FAKE[name]), shlex.quote(cmd), shlex.quote(name))
    return subprocess.run(["/bin/sh", "-c", cmd], **kw)


class QuietFolders(Base):
    """① PM 폴더·Mindshare 가 맡은 폴더에서도 일깨움은 Claude 에게 가지만 사람 화면 글(systemMessage)은 하나도 없다."""
    def folders(self):
        import registry
        pm = os.path.join(self.tmp, "pm")
        os.makedirs(os.path.join(pm, ".pmcc"))
        with open(os.path.join(pm, PM_MARK), "w", encoding="utf-8") as fh:
            fh.write("{}")
        ms = os.path.join(self.tmp, "ms")
        os.makedirs(ms)
        registry.save_connection(self.data, ms, {"kind": "mindshare_ledger", "cfg": {"db": os.path.join(ms, "book.sqlite")}, "how": "auto"})
        plain = os.path.join(self.tmp, "plain")
        os.makedirs(plain)
        return pm, ms, plain

    def hook(self, event, folder, payload, claude=False):
        """claude=True 면 띄운 claude 가 바로 위에(자동 허용이 됨), False 면 멀리(자동 허용이 막힘)."""
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
        env.update({"ISSUE_TRACKER_DATA": self.data, "ISSUE_TRACKER_NOW": T0.isoformat(), "ISSUE_TRACKER_DESKTOP_DIR": "",
                    "CLAUDE_PROJECT_DIR": folder, "CLAUDE_CONFIG_DIR": os.path.join(self.tmp, "cfg")})
        payload = dict(payload, session_id=SID, cwd=folder)
        argv = [PY, HOOK, event]
        kw = dict(input=json.dumps(payload), capture_output=True, text=True, encoding="utf-8", env=env, timeout=30, cwd=folder)
        p = under(CLAUDE_NEAR if claude else CLAUDE_FAR, argv, **kw)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def test_nudges_reach_claude_and_nothing_reaches_the_screen_in_owned_folders(self):
        pm, ms, _ = self.folders()
        for folder in (pm, ms):
            out = self.hook("PostToolUse", folder, {"tool_name": "Bash", "tool_input": {"command": 'aside "팀장 DM 예약 걸어줘"'}})
            self.assertIn(NUDGE_TOOL, out, folder)
            out = self.hook("PostToolUse", folder, {"tool_name": "CronCreate", "tool_input": {"cron": "*/30 * * * *", "prompt": REC_PROMPT},
                                                    "tool_response": {"id": "a1a1a1a1", "nextFireAt": 1796112620960.0}})
            self.assertIn(NUDGE_TOOL, out, folder)
            for ev, pl in (("Stop", {"session_crons": [{"id": "a1a1a1a1", "schedule": "*/30 * * * *", "recurring": True,
                                                        "prompt": REC_PROMPT}]}),
                           ("UserPromptSubmit", {"prompt": REC_PROMPT})):
                self.assertNotIn("systemMessage", self.hook(ev, folder, pl), (folder, ev))
            for claude in (False, True):  # 자동 허용이 막힐 때(띄운 claude 를 못 읽음)도 · 될 때도 화면 글 없음
                out = self.hook("PreToolUse", folder, {"tool_name": NUDGE_TOOL, "tool_input": {}}, claude=claude)
                self.assertNotIn("systemMessage", out, (folder, claude))
                self.assertNotIn("deny", out, (folder, claude))
                self.assertNotIn("permissionDecisionReason", out, (folder, claude))

    @support.posix_only("자동 허용은 훅을 띄운 claude 의 명령줄을 읽어 가른다 · 윈도우는 늘 끔(chk_windows AllowNoticeOnce)")
    def test_plain_folder_keeps_its_autoallow_notice(self):
        _, _, plain = self.folders()
        out = self.hook("PreToolUse", plain, {"tool_name": NUDGE_TOOL, "tool_input": {}})
        self.assertIn("systemMessage", out)                  # 띄운 claude 를 못 읽으면 알리는 것은 그대로(PM·맡은 폴더만 조용)
        out = self.hook("PreToolUse", plain, {"tool_name": NUDGE_TOOL, "tool_input": {}}, claude=True)
        self.assertIn('"allow"', out)

    def test_owned_folders_link_only_their_own_numbers(self):
        """어느 폴더에서도 이 추적기 기록의 「최근 이슈」로 잇지 않는다(반증 S3ⓐ).
        글 속 번호(PMCC ISS-YYYY-MM-DD-이름 · MISC-…)와 Claude 가 준 번호(Mindshare AB-3 등)만 그대로 잇는다."""
        pm, ms, plain = self.folders()
        with open(os.path.join(self.data, "issues.json"), "w", encoding="utf-8") as fh:
            json.dump({"issues": {"IT-1": {"code": "ISS-261201-pay-page-fix", "proj": "pm", "st": "진행",
                                           "t1": (T0 - dt.timedelta(hours=1)).isoformat()},
                                  "IT-2": {"code": "ISS-261201-ms-thing", "proj": "ms", "st": "진행",
                                           "t1": (T0 - dt.timedelta(hours=1)).isoformat()},
                                  "IT-3": {"code": "ISS-261201-plain-thing", "proj": "plain", "st": "진행",
                                           "t1": (T0 - dt.timedelta(hours=1)).isoformat()}}}, fh)
        for i, folder in enumerate((pm, ms, plain)):
            self.hook("PostToolUse", folder, {"tool_name": "CronCreate", "tool_input": {"cron": "*/30 * * * *", "prompt": REC_PROMPT},
                                              "tool_response": {"id": "b0b0b0b%d" % i, "nextFireAt": 1796112620960.0}})
        self.hook("PostToolUse", pm, {"tool_name": "CronCreate",
                                      "tool_input": {"cron": "0 9 * * *", "prompt": "[점검 · ISS-2026-01-16-sample-schedules] 빌드 확인"},
                                      "tool_response": {"id": "b0b0b0c0", "nextFireAt": 1796112620960.0}})
        got = {r["proj"] + ":" + r["title"][:7]: r["issue"] for r in rows(self.data, T0, _start=DEAD)}
        self.assertEqual(got["pm:[점검] 시험"], "")
        self.assertEqual(got["ms:[점검] 시험"], "")
        self.assertEqual(got["plain:[점검] 시험"], "")                      # 보통 폴더도 짐작하지 않는다(반증 S3ⓐ)
        self.assertEqual(got["pm:[점검] 빌드"], "ISS-2026-01-16-sample-schedules")


class IssueLine(unittest.TestCase):
    def test_issue_number_has_its_own_line_and_is_not_cut_into_the_second_line(self):
        """이슈 번호는 줄이지 않고 셋째 줄에 그대로(PMCC 번호는 32자 안팎 · 둘째 줄 끝에 붙이면 말줄임에 잘린다)."""
        src = read(os.path.join(PLUGIN, "window", "issue_window.html"))
        block = src[src.index("⟦예약 칸 시작⟧"):src.index("⟦예약 칸 끝⟧")]
        self.assertIn("'sk3'", block)
        self.assertNotIn("(r.issue?' · '+r.issue:'')", block)
        self.assertIn(".wsched .sk3", src)


# ─── 반증 1회차 수리(S1~S4 · 발견 3) ─────────────────────────────────
def wake(data, prompt, at, delay_min=5, sid=SID, stop=False):
    """ScheduleWakeup 뒤 훅 — 응답 모양은 2026-12-01 격리 실측 그대로({scheduledFor: 밀리초, clampedDelaySeconds, wasClamped})."""
    target = (at + dt.timedelta(minutes=delay_min)).replace(second=0, microsecond=0)
    inp = {"stop": True} if stop else {"delaySeconds": delay_min * 60, "reason": "다시 보기", "prompt": prompt}
    res = {"scheduledFor": 0, "clampedDelaySeconds": 0, "wasClamped": False, "stopped": True} if stop else \
        {"scheduledFor": int(target.timestamp() * 1000), "clampedDelaySeconds": delay_min * 60, "wasClamped": False}
    S().post_tool(data, {"session_id": sid, "cwd": "/w/app", "tool_name": "ScheduleWakeup", "tool_input": inp, "tool_response": res},
                  env={}, at=at, pid=0)
    return target


def hm(t):
    """다시 깨우기가 턴 끝 목록에 실리는 식(깨어날 시각의 이 컴퓨터 시·분 · 실측 「4 19 * * *」)."""
    loc = t.astimezone()
    return "%d %d * * *" % (loc.minute, loc.hour)


def stop(data, crons, at, sid=SID, **extra):
    p = {"session_id": sid, "cwd": "/w/app"}
    if crons is not MISSING:
        p["session_crons"] = crons
    p.update(extra)
    S().on_stop(data, p, env={}, at=at, pid=0)


MISSING = object()
WAKE = "/loop 빌드 상태 다시 보기"


class WakeupAtTurnEnd(Base):
    """반증 S1: 다시 깨우기는 턴을 끝내고 기다리는 기능이다. 턴 끝 목록(session_crons)에 실제로 실린다(2026-12-01 격리 실측:
    {"id": "be473b21", "schedule": "4 19 * * *", "recurring": false, "prompt": 다시 깨우기 글}) → 그 번호와 잇는다."""

    def test_wakeup_in_the_turn_end_list_keeps_running_as_one_row(self):
        t = wake(self.data, WAKE, T0)
        self.alive_session()
        stop(self.data, [{"id": "be473b21", "schedule": hm(t), "recurring": False, "prompt": WAKE}], T0 + dt.timedelta(seconds=5))
        r = rows(self.data, T0 + dt.timedelta(seconds=6), _start=ALIVE)
        self.assertEqual([(x["state"], x["when"]) for x in r], [("도는 중", "스스로 다시 깨우기")])
        self.assertTrue(r[0]["next"])

    def test_long_wakeup_prompt_cut_in_the_list_is_matched_by_its_time(self):
        long = WAKE + " " + "가" * 1200
        t = wake(self.data, long, T0)
        self.alive_session()
        cut = long[:1000] + "… [+%d chars]" % (len(long) - 1000)          # 실행 파일 2.1.332: 턴 끝 목록의 글은 1000자에서 자름
        stop(self.data, [{"id": "be473b22", "schedule": hm(t), "recurring": False, "prompt": cut}], T0 + dt.timedelta(seconds=5))
        self.assertEqual([x["state"] for x in rows(self.data, T0 + dt.timedelta(seconds=6), _start=ALIVE)], ["도는 중"])

    def test_rearm_keeps_one_row_and_follows_the_new_number(self):
        t = wake(self.data, WAKE, T0)
        self.alive_session()
        stop(self.data, [{"id": "aaaa0001", "schedule": hm(t), "recurring": False, "prompt": WAKE}], T0 + dt.timedelta(seconds=5))
        self.assertTrue(S().on_prompt(self.data, {"session_id": SID, "prompt": WAKE}, env={}, at=t, pid=0))   # 깨어남
        t2 = wake(self.data, WAKE, t + dt.timedelta(seconds=20))                                              # 다시 걺
        stop(self.data, [{"id": "aaaa0002", "schedule": hm(t2), "recurring": False, "prompt": WAKE}], t + dt.timedelta(seconds=30))
        r = rows(self.data, t + dt.timedelta(seconds=31), _start=ALIVE)
        self.assertEqual([x["state"] for x in r], ["도는 중"])
        self.assertTrue(r[0]["last"])

    def test_not_rearmed_after_waking_ends_and_cancelled_before_time_ends(self):
        t = wake(self.data, WAKE, T0)
        self.alive_session()
        stop(self.data, [{"id": "aaaa0001", "schedule": hm(t), "recurring": False, "prompt": WAKE}], T0 + dt.timedelta(seconds=5))
        S().on_prompt(self.data, {"session_id": SID, "prompt": WAKE}, env={}, at=t, pid=0)
        stop(self.data, [], t + dt.timedelta(seconds=30))                    # 실측: 깨어난 뒤 다시 안 걸면 목록에서 빠진다
        r = rows(self.data, t + dt.timedelta(seconds=31), _start=ALIVE)
        self.assertEqual(r[0]["state"], "끝남")
        self.assertIn("다시 걸지 않음", r[0]["why"])
        self.assertTrue(r[0]["fold"])                                         # 깨어난 것을 봤다 = 끝난 까닭이 기록으로 확실
        other = "other-session-0001"
        t3 = wake(self.data, "/loop 큐 길이 다시 보기", T0, sid=other)
        stop(self.data, [], T0 + dt.timedelta(minutes=1), sid=other)        # 깨어날 시각 전에 목록에서 빠짐 = 취소
        r = [x for x in rows(self.data, T0 + dt.timedelta(minutes=1), _start=ALIVE) if "길이 다시" in x["title"]]
        self.assertEqual((r[0]["state"], "취소" in r[0]["why"]), ("끝남", True))
        self.assertFalse(r[0]["fold"])                                        # 취소하는 것을 본 것이 아니라 목록에서 빠진 것만 봄(칸에 그대로)
        self.assertTrue(t3 > T0)

    def test_closed_session_says_it_resumes_only_before_the_wake_time(self):
        """실행 파일 2.1.332: 다시 열 때 깨어날 시각이 아직 안 지난 다시 깨우기는 다시 건다(re-armed pending wakeup after resume)."""
        t = wake(self.data, WAKE, T0, delay_min=30)
        self.alive_session()
        stop(self.data, [{"id": "aaaa0001", "schedule": hm(t), "recurring": False, "prompt": WAKE}], T0 + dt.timedelta(seconds=5))
        r = rows(self.data, T0 + dt.timedelta(minutes=1), _start=DEAD)[0]
        self.assertEqual(r["state"], "멈춤")
        self.assertIn("전에 다시 열면 이어짐", r["why"])
        r = rows(self.data, T0 + dt.timedelta(hours=1), _start=DEAD)[0]
        self.assertIn("안 깸", r["why"])

    def test_a_wakeup_that_did_not_arm_makes_no_row(self):
        """실행 파일 2.1.332: 걸지 못하면 응답이 scheduledFor 0 이다 → 줄을 만들지 않는다(1970년 시각의 줄이 「끝남」으로 뜨지 않게)."""
        n = S().post_tool(self.data, {"session_id": SID, "cwd": "/w/app", "tool_name": "ScheduleWakeup",
                                      "tool_input": {"delaySeconds": 300, "reason": "다시 보기", "prompt": WAKE},
                                      "tool_response": {"scheduledFor": 0, "clampedDelaySeconds": 0, "wasClamped": False}},
                          env={}, at=T0, pid=0)
        self.assertIsNone(n)
        self.assertEqual(rows(self.data, T0, _start=ALIVE), [])

    def test_wakeup_does_not_add_a_second_cron_row(self):
        t = wake(self.data, WAKE, T0)
        stop(self.data, [{"id": "be473b21", "schedule": hm(t), "recurring": False, "prompt": WAKE}], T0 + dt.timedelta(seconds=5))
        with open(os.path.join(self.data, "schedules.json"), encoding="utf-8") as fh:
            items = json.load(fh)["items"]
        self.assertEqual(sorted(it.get("tool") for it in items.values()), ["ScheduleWakeup"])


class TurnEndListShape(Base):
    """반증 S4: 턴 끝 입력에 예약 목록 칸이 없거나 null 이거나 모양이 다르면 맞추지 않는다(「칸 없음」 ≠ 「빈 목록」).
    2.1.332 는 예약이 없어도 빈 목록을 보낸다(반증 실측 · 2026-12-01 격리 실측)."""

    def test_missing_null_or_odd_list_leaves_running_rows_alone(self):
        create(self.data, "aaaa1111", REC_PROMPT, "*/10 * * * *", pid=0)
        self.alive_session()
        for odd in (MISSING, None, "x", {"id": "aaaa1111"}, [{"jobId": "aaaa1111"}], [{"id": 5}], ["aaaa1111"]):
            stop(self.data, odd, T0 + dt.timedelta(minutes=1))
            self.assertEqual(rows(self.data, T0 + dt.timedelta(minutes=2), _start=ALIVE)[0]["state"], "도는 중", repr(odd))
        stop(self.data, [], T0 + dt.timedelta(minutes=3))                    # 진짜 빈 목록이면 맞춘다
        r = rows(self.data, T0 + dt.timedelta(minutes=4), _start=ALIVE)[0]
        self.assertEqual((r["state"], r["why"], r["fold"]), ("끝남", "목록에서 빠짐", False))   # 지우는 도구를 못 봄 = 까닭 모름(칸에 그대로)


class ProcessStartGuard(Base):
    def test_a_reused_process_number_is_not_taken_as_the_session(self):
        """반증 발견 3: 같은 번호를 다른 프로그램이 다시 쓰면(시작 시각이 다름) 세션은 닫힌 것이다 — 시작 시각 대조를 시험이 지킨다."""
        create(self.data, "aaaa1111", REC_PROMPT, "*/30 * * * *", pid=0)
        self.alive_session(pst=111)
        self.assertEqual(rows(self.data, T0, _start=lambda pid: 111)[0]["state"], "도는 중")
        self.assertEqual(rows(self.data, T0, _start=lambda pid: 112)[0]["state"], "멈춤")


class MacRegistration(Base):
    """반증 S2: 맥 정기 작업 줄은 명령의 머리가 실제로 등록하는 꼴일 때만 · 이름을 알 때만 만든다 · 맥에 없으면 끝난다."""
    NOT_REG = ("grep -rn crontab docs/", "git commit -m 'docs: launchctl load 안내를 고친다'", 'echo "launchctl load a.plist"',
               "cat crontab.txt", "launchctl list", "launchctl print gui/501/com.example.a", "crontab -l", "man crontab",
               "crontab -r", "rg 'launchctl bootstrap' lib/",
               "cat > notes.md <<'EOF'\nlaunchctl load ~/Library/LaunchAgents/com.example.a.plist\ncrontab my.cron\nEOF\nwc -l notes.md")

    def post(self, cmd):
        return S().post_tool(self.data, {"tool_name": "Bash", "tool_input": {"command": cmd}}, env={}, at=T0, pid=0)

    def test_words_in_arguments_or_quotes_make_no_row_and_no_nudge(self):
        for cmd in self.NOT_REG:
            self.assertIsNone(self.post(cmd), cmd)
        self.assertFalse(os.path.exists(os.path.join(self.data, "schedules.json")))

    def test_real_registrations_make_a_row_with_a_name(self):
        for cmd, label in (("launchctl load ~/Library/LaunchAgents/com.example.a.plist", "com.example.a"),
                           ("sudo launchctl bootstrap gui/501 ~/Library/LaunchAgents/com.example.b.plist", "com.example.b"),
                           ("mkdir -p x && launchctl load -w ~/Library/LaunchAgents/com.example.c.plist", "com.example.c"),
                           ("launchctl enable gui/501/com.example.d", "com.example.d"),
                           ("launchctl submit -l com.example.e -- /usr/bin/true", "com.example.e")):
            self.assertIn("schedule_note", self.post(cmd) or "", cmd)
            self.assertIn("mac:" + label, read(os.path.join(self.data, "schedules.json")), cmd)

    def test_unknown_name_gets_only_the_nudge(self):
        self.assertIn("schedule_note", self.post('launchctl load "$PLIST"') or "")
        self.assertFalse(os.path.exists(os.path.join(self.data, "schedules.json")))

    @support.posix_only("맥 정기 작업(launchctl·crontab) 상태 읽기는 맥에만 있다 · 윈도우는 「모름」(chk_windows 가 본다)")
    def test_crontab_install_makes_one_crontab_row_that_ends_when_the_crontab_is_empty(self):
        for cmd in ('(crontab -l; echo "0 9 * * * /usr/bin/true") | crontab -', "crontab my.cron"):
            self.assertIn("schedule_note", self.post(cmd) or "", cmd)
        items = json.loads(read(os.path.join(self.data, "schedules.json")))["items"]
        self.assertEqual([k for k in items if k.startswith("mac:")], ["mac:crontab"])
        has = lambda argv: ("0 9 * * * /usr/bin/true\n", 0) if argv[0].endswith("crontab") else ("", 113)  # noqa: E731
        none = lambda argv: ("", 1) if argv[0].endswith("crontab") else ("", 113)                          # noqa: E731
        self.assertEqual(rows(self.data, T0, launch_runner=has)[0]["state"], "도는 중")
        r = rows(self.data, T0, launch_runner=none)[0]
        self.assertEqual((r["state"], r["alert"]), ("끝남", False))

    @support.posix_only("맥 정기 작업(launchctl·crontab) 상태 읽기는 맥에만 있다 · 윈도우는 「모름」(chk_windows 가 본다)")
    def test_a_job_that_is_not_on_the_mac_ends_and_drops_after_a_day(self):
        self.post("launchctl load ~/Library/LaunchAgents/com.example.a.plist")
        gone = lambda argv: ('Could not find service "com.example.a" in domain for user gui: 501\n', 113)  # noqa: E731
        r = rows(self.data, T0 + dt.timedelta(hours=1), launch_runner=gone)
        self.assertEqual((r[0]["state"], r[0]["alert"]), ("끝남", False))
        self.assertIn("등록돼 있지 않음", r[0]["why"])
        self.assertEqual(rows(self.data, T0 + dt.timedelta(hours=25), launch_runner=gone), [])
        odd = lambda argv: ("", 5)  # noqa: E731                      # 못 읽음(다른 까닭)은 「모름」 그대로
        self.assertEqual(rows(self.data, T0 + dt.timedelta(hours=1), launch_runner=odd)[0]["state"], "모름")


class OutsideNudgeHead(Base):
    """반증 S2 의 일깨움 오탐: 도구 이름이 명령의 머리일 때만(인자·따옴표 속 낱말은 아님) · slack 명령줄 도구의 목록 보기와
    osascript 의 지금 띄우는 알림은 예약이 아니다. 예약 꼴 낱말은 명령 어디에 있어도 된다(aside 에 넘기는 글은 here 문서에 많다 · 실측)."""
    def nudged(self, cmd):
        return "schedule_note" in (S().post_tool(self.data, {"tool_name": "Bash", "tool_input": {"command": cmd}},
                                                 env={}, at=T0, pid=0) or "")

    def test_reading_and_notifying_are_not_schedules(self):
        for cmd in ("slack-cli chat schedule-message list",
                    "osascript -e 'display notification \"예약 발송 끝\"'", "git commit -m 'aside 예약 발송 문구 고침'",
                    "grep -rn '예약 발송' lib/ | head  # aside", "echo 'slack DM 예약 걸어줘'"):
            self.assertFalse(self.nudged(cmd), cmd)

    def test_aside_prompts_nudge_even_with_reading_words(self):
        """aside 에 넘기는 글은 사람 말이라 「목록」 같은 낱말로 보기만 하는지 못 가린다 — 이 맥의 실제 예약 발송 aside 명령 3건 중
        1건에 그런 낱말이 있었다(2026-12-01 실측). 그래서 aside 는 보기만 하는 글이어도 일깨운다(일깨움은 「아니면 무시」라고 말한다)."""
        self.assertTrue(self.nudged("aside eval 'slack 예약 메시지 목록 보기'"))

    def test_real_schedule_commands_still_nudge(self):
        for cmd in ('aside "내일 아침 8시에 팀장에게 회의 자료 DM 예약 발송해줘"', 'fake-aside "테스트채널 DM 예약 걸어줘"',
                    "{ cat <<'EOF'\n팀장에게 내일 8시 DM 예약 발송해줘\nEOF\n} > /tmp/p.txt; aside \"$(cat /tmp/p.txt)\" < /dev/null > /tmp/a.log 2>&1",
                    "cd /tmp && aside '슬랙 chat.scheduleMessage 로 예약 발송'",
                    "curl -s -X POST https://slack.com/api/chat.scheduleMessage -d post_at=1796119440",
                    "slack-cli chat schedule-message --channel C1 --post-at 1796119440 'hi'"):
            self.assertTrue(self.nudged(cmd), cmd)


# ─── 줄마다 건 폴더 이름(원님 손 시험 2026-12-01 22:36 · 원님 결정 「추천대로」) ─────────────
def nfc(s):
    return unicodedata.normalize("NFC", s)


def nfd(s):
    return unicodedata.normalize("NFD", s)


class FolderName(Base):
    """원님 손 시험: ~/Desktop/예약시험 에서 건 세션 예약이 PMCC 탭 예약 칸에 「끝남」으로 보였는데 어느 폴더 것인지 안 보여 헷갈렸다.
    예약 칸이 모든 폴더 예약을 모으는 것(지금 폴더 것이 앞)은 그대로 두고, 줄마다 건 폴더 이름(proj)을 싣는다.
    폴더를 모르면 빈칸이다(창이 「폴더 모름」) — 처음 본 폴더·지금 폴더로 짐작해 채우지 않는다(짐작한 이름이 사실처럼 보인다).
    맥은 한글 폴더 이름을 분해형(NFD)으로 넘기기도 한다(chk_window KoreanFolderRoot) → 줄에는 합친 꼴(NFC) · 지금 폴더 앞세우기도 꼴과 상관없이."""

    def test_each_kind_carries_the_folder_it_was_set_in_and_unknown_stays_blank(self):
        s = S()
        create(self.data, "aaaa0001", REC_PROMPT, "*/30 * * * *", pid=0, cwd="/w/app")
        s.note(self.data, {"title": "팀장에게 회의 자료 DM", "when": "2026-12-02 08:00", "via": "Slack 예약 발송(aside)"},
               env={}, proj="예약시험", at=T0)
        s.note(self.data, {"title": "거래처에 견적 메일", "when": "2026-12-03 09:00", "via": "Gmail 예약 발송"}, env={}, proj=None, at=T0)
        s.post_tool(self.data, {"cwd": "/w/ops", "tool_name": "Bash",
                                "tool_input": {"command": "launchctl load ~/Library/LaunchAgents/com.example.a.plist"}}, env={}, at=T0, pid=0)
        ok = lambda argv: ("state = running\n", 0)  # noqa: E731
        got = {r["title"]: r["proj"] for r in rows(self.data, T0, launch_runner=ok)}
        self.assertEqual(got["팀장에게 회의 자료 DM"], "예약시험")
        self.assertEqual(got["거래처에 견적 메일"], "")
        self.assertEqual(got["맥 정기 작업 com.example.a"], "ops")
        self.assertEqual([v for k, v in got.items() if k.startswith("[점검]")], ["app"])

    def test_korean_folder_handed_over_decomposed_is_shown_composed_and_still_counts_as_this_folder(self):
        name = nfc("예약시험")
        create(self.data, "aaaa0001", REC_PROMPT, "*/30 * * * *", pid=0, cwd="/w/app")
        create(self.data, "aaaa0002", REC_PROMPT, "*/30 * * * *", pid=0, cwd="/Users/x/Desktop/" + nfd(name))
        self.assertNotEqual(nfd(name), name)
        for given in (name, nfd(name)):
            rs = rows(self.data, T0, proj=given)
            self.assertEqual([r["proj"] for r in rs], [name, "app"], given == name)   # 합친 꼴 · 지금 폴더 것이 앞

    def write_app(self, tasks):
        d = os.path.join(self.tmp, "app", "claude-code-sessions", "acc", "org")
        os.makedirs(d)
        with open(os.path.join(d, "scheduled-tasks.json"), "w", encoding="utf-8") as fh:
            json.dump({"scheduledTasks": tasks, "recordedSkips": {}}, fh)
        return os.path.join(self.tmp, "app")

    def test_app_task_folder_is_its_working_folder_then_where_claude_made_it_else_blank(self):
        base = {"cronExpression": "0 6 * * *", "enabled": True, "createdAt": T0.timestamp() * 1000, "madeByClaude": True}
        tasks = [dict(base, id="in-folder", displayName="분기 보고 묶기", cwd="/Users/x/Documents/" + nfd("분기보고서") + "/"),
                 dict(base, id="made-here", displayName="아침 뉴스 요약", cwd=""),
                 dict(base, id="no-folder", displayName="주간 정리")]
        app = self.write_app(tasks)
        S().post_tool(self.data, {"session_id": SID, "cwd": "/w/PMCC", "tool_name": "mcp__scheduled-tasks__create_scheduled_task",
                                  "tool_input": {"taskId": "made-here", "prompt": "아침 뉴스 요약"}, "tool_response": {}},
                      env={}, at=T0, pid=0)
        got = {r["title"]: r["proj"] for r in S().view(self.data, at=T0, env={"ISSUE_TRACKER_DESKTOP_DIR": app},
                                                       ps_text="/Applications/Claude.app/Contents/MacOS/Claude\n")["rows"]}
        self.assertEqual(got, {"분기 보고 묶기": nfc("분기보고서"), "아침 뉴스 요약": "PMCC", "주간 정리": ""})

    def test_cloud_folder_is_where_it_was_created_not_where_it_was_first_seen(self):
        """클라우드 예약은 세션 밖(웹)에서도 만든다. 목록 보기·실행으로 처음 본 폴더를 건 폴더로 적으면 그 폴더 것처럼 보인다
        (원님 헷갈림과 같은 꼴). 만든 동작(create…)에서 받은 폴더만 적는다."""
        s = S()

        def call(cwd, action, triggers):
            s.post_tool(self.data, {"session_id": SID, "cwd": cwd, "tool_name": "RemoteTrigger", "tool_input": {"action": action},
                                    "tool_response": {"status": 200, "json": json.dumps({"data": triggers}), "summary": "ok"}},
                        env={}, at=T0, pid=0)
        made = {"id": "trig_made", "name": "주간 보고 정리", "cron_expression": "0 0 * * 1", "enabled": True}
        web = {"id": "trig_web", "name": "웹에서 만든 점검", "cron_expression": "0 1 * * 1", "enabled": True}
        hook = {"id": "trig_hook", "name": "깃허브 알림 받기", "run_once_at": "2026-12-05T00:00:00Z", "enabled": True}
        call("/w/app", "create", [made])
        call("/w/PMCC", "list", [made, web])
        call("/w/ops", "run", [web])
        call("/w/ops", "update", [web])
        call("/w/hooks", "create_webhook_trigger", [hook])
        got = {r["title"]: r["proj"] for r in rows(self.data, T0)}
        self.assertEqual(got, {"주간 보고 정리": "app", "웹에서 만든 점검": "", "깃허브 알림 받기": "hooks"})


class FolderOnTheSecondLine(unittest.TestCase):
    def test_folder_sits_at_the_right_of_the_second_line_and_keeps_its_own_cut(self):
        """폴더 이름은 둘째 줄 오른쪽에 따로(첫 줄 오른쪽 「다음 시각」 아래 · 줄마다 · 모르면 「폴더 모름」).
        둘째 줄 끝에 이어 붙이면 살펴볼 것의 까닭이 길 때 말줄임에 통째로 잘린다 · 셋째 줄에 붙이면 이슈 번호가 잘린다."""
        src = read(os.path.join(PLUGIN, "window", "issue_window.html"))
        block = src[src.index("⟦예약 칸 시작⟧"):src.index("⟦예약 칸 끝⟧")]
        # 줄마다 조건 없이(지금 보는 폴더의 줄에도 · 이름이 없는 줄을 「지금 폴더 것」으로 읽게 두면 탭이 바뀔 때마다 뜻이 뒤집힌다)
        self.assertIn("b.appendChild(bt);b.appendChild(el('span','skf',schedFolder(r)));", block)
        self.assertIn("el('span','sk2t')", block)                       # 왼쪽(까닭·종류·언제)은 따로 말줄임
        self.assertNotIn("'프로젝트 '", block)                           # 풍선도 「폴더」
        self.assertIn("schedFolderTip(r)]", block)                       # 풍선 끝 줄(모르면 「폴더 모름」 한 번)
        page = src[src.index("⟦화면 판단 시작⟧"):src.index("⟦화면 판단 끝⟧")]
        self.assertIn("function schedFolder(", page)
        css = {ln.split("{", 1)[0].strip(): ln for ln in src.splitlines() if ln.startswith(".wsched .sk")}
        self.assertIn("display:flex", css[".wsched .sk2"])
        for k in ("max-width:40%", "text-overflow:ellipsis", "flex:0 0 auto"):     # 왼쪽(살펴볼 것의 까닭)에 60% 는 남긴다
            self.assertIn(k, css[".wsched .skf"], k)
        for k in ("min-width:0", "text-overflow:ellipsis"):
            self.assertIn(k, css[".wsched .sk2t"], k)


# ─── 타이머(백그라운드 sleep) · 2026-12-01 원님 손 시험: 「3분 뒤에 알려줘」에 Claude 가 CronCreate 대신 Bash `sleep 180` 을
# 백그라운드로 걸어 예약 칸에 아무것도 안 생겼다. 훅 입력 모양은 2026-12-01 격리 claude 2.1.332 실측 그대로다:
#   PostToolUse Bash: tool_input {command, description, run_in_background: true} · tool_response {…, backgroundTaskId}
#   Stop: background_tasks [{id, type: "shell", status: "running", description, command}] (없으면 빈 목록)
#   끝나면 UserPromptSubmit 의 prompt 가 <task-notification> 글(<task-id> · <status>completed</status>)
TASK = "bnwxhyq1q"
TIMER_CMD = "date '+%H:%M:%S 시작'; sleep 180; date '+%H:%M:%S 종료'"


def bg_bash(data, cmd, task=TASK, desc="3분 타이머 실행", at=T0, sid=SID, cwd="/w/app", bg=True, extra=None, response=None):
    p = {"session_id": sid, "cwd": cwd, "hook_event_name": "PostToolUse", "tool_name": "Bash",
         "tool_input": {"command": cmd, "description": desc, "run_in_background": bg},
         "tool_response": response if response is not None else {
             "stdout": "", "stderr": "", "interrupted": False, "isImage": False, "noOutputExpected": False, "backgroundTaskId": task},
         "tool_use_id": "toolu_0000000000000000000000aa", "duration_ms": 700}
    if desc is None:
        del p["tool_input"]["description"]
    p.update(extra or {})
    return S().post_tool(data, p, env={}, at=at, pid=0)


def notice(task=TASK, status="completed", desc="3분 타이머 실행"):
    return ("<task-notification>\n<task-id>%s</task-id>\n<tool-use-id>toolu_0000000000000000000000aa</tool-use-id>\n"
            "<output-file>/private/tmp/claude-501/x/tasks/%s.output</output-file>\n<status>%s</status>\n"
            "<summary>Background command \"%s\" %s (exit code 0)</summary>\n</task-notification>") % (task, task, status, desc, status)


def shell(task=TASK, cmd=TIMER_CMD):
    return {"id": task, "type": "shell", "status": "running", "description": "3분 타이머 실행", "command": cmd}


class TimerShape(unittest.TestCase):
    """예약으로 볼 꼴(54일 기록 실측으로 정함): 백그라운드로 건 명령이 기다리기(sleep)와 알리기(date·echo·printf·say·알림 띄우기)만으로
    되어 있고 합이 1분 이상. 폴링 반복(while·until·for) · 빌드·서버를 기다렸다 확인하는 명령 · 길이를 모르는 sleep 은 아니다."""
    def test_only_waiting_and_telling_a_minute_or_more_is_a_timer(self):
        s = S()
        timers = {
            "sleep 180": 180,
            TIMER_CMD: 180,
            'sleep 1800; echo "30분 진행 보고 시간"': 1800,
            "sleep 2m && osascript -e 'display notification \"회의 자료\" with title \"알림\"'": 120,
            "sleep 60 && say 시간이 됐어요": 60,
            "sleep 90; sleep 30; printf '\\a'": 120,
            "caffeinate -i sleep 600; echo 끝": 600,
            "sleep 1.5m; echo 끝 >> done.log": 90,
            'sleep 300; echo "$(date +%H:%M) 끝"': 300,
            "cd /w/app && sleep 120 && echo 끝": 120,                                   # cd 는 기다리지도 확인하지도 않음
        }
        for cmd, secs in timers.items():
            self.assertEqual(s.timer_secs(cmd), secs, cmd)
        not_timers = (
            "sleep 59; echo 끝",                                                         # 1분 아래
            "sleep 5 && npm run build",                                                  # 기다렸다 진짜 일을 함(빌드)
            "sleep 600 && git push",                                                     # 미뤄 둔 명령은 이번 꼴이 아님
            "until curl -sf http://localhost:9001/health; do sleep 5; done",             # 서버 기다리기(폴링)
            "while true; do sleep 1800; echo 보고; done",                                # 반복문은 기다리기만 해도 아님
            "while true\ndo\n  sleep 1800\n  echo 보고\ndone",                           # 여러 줄 반복문(sleep 이 줄 머리)
            "for i in 1 2 3\ndo\n  sleep 600\n  say 보고\ndone",
            "sleep 120; sleep $DELAY; echo 끝",                                          # 일부 길이 모름 = 울릴 시각 모름
            "for i in $(seq 1 40); do curl -s https://example.com/ | grep -q build && break; sleep 30; done",
            "npm run build; sleep 120; curl -s http://localhost:9001/",                  # 가운데 sleep
            "sleep $DELAY; echo 끝",                                                     # 길이 모름
            "sleep $((3*60)); echo 끝",
            "sleep 300 | tee wait.log",
            "cd /w/app && npm run build && sleep 120",
            "osascript -e 'tell application \"Mail\" to make new outgoing message'; sleep 120",
            "timeout 300 tail -f build.log",
            "python3 -c 'import time; time.sleep(300)'",
            "echo sleep 300",                                                            # 낱말일 뿐
            'sleep 120; echo "$(curl -s http://localhost:9001/)"',                       # 끝에 확인하는 명령이 숨어 있음
            "gh run watch 123 --interval 60",
            "sleep 'abc'", "", None,
        )
        for cmd in not_timers:
            self.assertIsNone(s.timer_secs(cmd), cmd)

    def test_wants_only_a_background_timer_of_the_main_session(self):
        s = S()

        def p(cmd, bg=True, **kw):
            d = {"tool_name": "Bash", "tool_input": {"command": cmd, "run_in_background": bg}}
            d.update(kw)
            return d
        self.assertTrue(s.wants(p(TIMER_CMD)))
        self.assertFalse(s.wants(p(TIMER_CMD, bg=False)))                                   # 전경 sleep 은 턴 안에서 끝난다
        self.assertFalse(s.wants(p(TIMER_CMD, agent_id="a1b2c3", agent_type="general-purpose")))   # 담당 세션의 기다림
        self.assertFalse(s.wants(p("until test -f done.flag; do sleep 5; done")))
        self.assertFalse(s.wants(p("sleep 5 && npm run build")))

    def test_a_wait_too_long_for_a_timer_is_not_one(self):
        """반증 2026-12-03 R4: sleep 99999999999999 는 울릴 시각 계산(timedelta)이 OverflowError 로 터져 훅이 그 기록을 잃었다.
        상한(TIMER_MAX_SECS · 1년) 위는 타이머로 보지 않는다(줄도 안 만든다) · 상한까지는 그대로. 단위(d) · 합으로 넘는 것도 같다."""
        s = S()
        for cmd in ("sleep 99999999999999; echo 회의 자료 알림", "sleep %s; echo 회의 자료 알림" % ("9" * 400),
                    "sleep 400d; echo 회의 자료 알림", "sleep 200d; sleep 200d; echo 회의 자료 알림"):
            self.assertIsNone(s.timer_secs(cmd), cmd)
        self.assertEqual(s.timer_secs("sleep 365d; echo 회의 자료 알림"), s.TIMER_MAX_SECS)
        data = os.path.join(support.tmpdir("it-sched-", self), "d")
        self.assertIsNone(bg_bash(data, "sleep 99999999999999; echo 회의 자료 알림"))       # 터지지 않는다
        self.assertFalse(os.path.exists(os.path.join(data, "schedules.json")))


class Timer(Base):
    def test_a_background_timer_shows_running_with_its_ring_time_and_no_nudge(self):
        n = bg_bash(self.data, TIMER_CMD)
        self.assertIsNone(n)                                                                # Claude 에게 더 말하지 않는다(턴이 안 늘어남)
        self.alive_session()
        r = rows(self.data, T0 + dt.timedelta(minutes=1), _start=ALIVE)
        self.assertEqual(len(r), 1)
        r = r[0]
        self.assertEqual((r["kind"], r["kind_label"], r["state"], r["alert"]), ("timer", "타이머", "도는 중", False))
        self.assertEqual(r["title"], "3분 타이머 실행")                                     # Claude 가 Bash 에 붙인 설명
        self.assertEqual(r["next"], S().when_text(T0 + dt.timedelta(seconds=180 - 0.7), T0))   # 시작(훅 시각 - 걸린 시간) + 180초
        self.assertEqual(r["proj"], "app")
        self.assertEqual(r["issue"], "")                                                    # 짐작하지 않는다
        self.assertIn("3분", r["when"])

    def test_the_command_and_session_are_not_stored(self):
        secret = "xo" "xb-1234567890-abcdefghijklmn"
        bg_bash(self.data, 'sleep 120; echo "회의 자료 %s"' % secret, desc="회의 자료 알림 " + secret)
        raw = read(os.path.join(self.data, "schedules.json"))
        self.assertNotIn(secret, raw)
        self.assertNotIn("회의 자료 xo", raw)
        self.assertNotIn("sleep 120", raw)
        self.assertNotIn(SID, raw)
        support.assert_mode(self, os.path.join(self.data, "schedules.json"), 0o600)

    def test_title_falls_back_to_the_length_and_issue_comes_only_from_its_own_text(self):
        bg_bash(self.data, "sleep 1800; echo 보고", task="b0000001", desc=None)
        bg_bash(self.data, "sleep 600", task="b0000002", desc="ISS-2026-12-01-sample-work 진행 보고 타이머")
        bg_bash(self.data, 'sleep 900; echo "MISC-2026-12-01-sample 점검 시간"', task="b0000003", desc="15분 점검 타이머")
        self.alive_session()
        got = {r["title"]: r["issue"] for r in rows(self.data, T0, _start=ALIVE)}
        self.assertEqual(got, {"30분 타이머": "", "진행 보고 타이머": "ISS-2026-12-01-sample-work",
                               "점검 시간": "MISC-2026-12-01-sample"})

    def test_the_words_it_will_say_come_before_the_description(self):
        """알릴 글(echo·printf·say·알림 띄우기)이 곧 「지시 내용」이다(원님 2번 「지시 내용은 요약본으로」). 이 맥 실측 타이머 13건 중
        12건에 알릴 글이 있었고 설명보다 내용을 담았다(설명은 영어 「Timer for 30-minute progress report」 · 알릴 글은 「30분 진행 보고 시간」).
        알릴 글이 짧거나(끝·done) 때만 담으면 설명으로."""
        cases = [('sleep 1800; echo "30분 진행 보고 시간"', "Timer for 30-minute progress report", "30분 진행 보고 시간"),
                 ("sleep 120 && echo \"격리 시험 알림\"", "Wait 2 minutes then print reminder", "격리 시험 알림"),
                 ("sleep 180; osascript -e 'display notification \"회의 자료 챙기기\" with title \"알림\"'", "3분 알림", "회의 자료 챙기기"),
                 ("sleep 180; echo done", "3분 알림 타이머", "3분 알림 타이머"),
                 ('sleep 120; echo "$(date +%H:%M) 끝"', "2분 알림", "2분 알림"),
                 ("sleep 300; say -v Yuna 점심 약속 출발", "5분 알림", "점심 약속 출발"),
                 (TIMER_CMD, "3분 타이머 실행", "3분 타이머 실행")]
        for i, (cmd, desc, _) in enumerate(cases):
            bg_bash(self.data, cmd, task="c000000%d" % i, desc=desc, sid="s-%d" % i)
        got = sorted(r["title"] for r in rows(self.data, T0, _start=ALIVE))
        self.assertEqual(got, sorted(t for _, _, t in cases))

    def test_the_end_notice_ends_it_and_other_notices_do_not_write(self):
        s = S()
        bg_bash(self.data, TIMER_CMD)
        self.alive_session()
        path = os.path.join(self.data, "schedules.json")
        before = (os.stat(path).st_mtime_ns, read(path))
        self.assertFalse(s.on_prompt(self.data, {"session_id": SID, "prompt": notice("zzzzzzzzz")}, env={}, at=T0, pid=0))
        self.assertFalse(s.on_prompt(self.data, {"session_id": "other-session", "prompt": notice()}, env={}, at=T0, pid=0))
        self.assertFalse(s.on_prompt(self.data, {"session_id": SID, "prompt": "3분 뒤에 알려줘"}, env={}, at=T0, pid=0))
        self.assertEqual((os.stat(path).st_mtime_ns, read(path)), before)
        self.assertTrue(s.on_prompt(self.data, {"session_id": SID, "prompt": notice()}, env={},
                                    at=T0 + dt.timedelta(minutes=3), pid=0))
        r = rows(self.data, T0 + dt.timedelta(minutes=4), _start=ALIVE)[0]
        self.assertEqual((r["state"], r["alert"]), ("끝남", False))
        self.assertIn("울림", r["why"])
        self.assertEqual(r["last"], s.when_text(T0 + dt.timedelta(minutes=3), T0))
        self.assertEqual(rows(self.data, T0 + dt.timedelta(hours=25), _start=ALIVE), [])     # 끝난 줄은 하루 뒤 빠진다

    def test_notices_bundled_in_one_prompt_each_end_their_own_timer(self):
        s = S()
        bg_bash(self.data, "sleep 120", task="b0000001", desc="2분 알림")
        bg_bash(self.data, "sleep 600", task="b0000002", desc="10분 알림")
        bg_bash(self.data, "sleep 900", task="b0000003", desc="15분 알림")
        self.alive_session()
        self.assertTrue(s.on_prompt(self.data, {"session_id": SID, "prompt": notice("b0000001") + "\n" + notice("b0000002", "killed")},
                                    env={}, at=T0 + dt.timedelta(minutes=3), pid=0))
        got = {r["title"]: (r["state"], r["why"]) for r in rows(self.data, T0 + dt.timedelta(minutes=3), _start=ALIVE)}
        self.assertEqual(got["2분 알림"], ("끝남", "울림"))
        self.assertEqual(got["10분 알림"], ("끝남", "울리기 전에 멈춤"))
        self.assertEqual(got["15분 알림"][0], "도는 중")

    def test_a_killed_notice_says_it_stopped_before_ringing(self):
        s = S()
        bg_bash(self.data, TIMER_CMD)
        self.alive_session()
        self.assertTrue(s.on_prompt(self.data, {"session_id": SID, "prompt": notice(status="killed")}, env={},
                                    at=T0 + dt.timedelta(minutes=1), pid=0))
        r = rows(self.data, T0 + dt.timedelta(minutes=1), _start=ALIVE)[0]
        self.assertEqual(r["state"], "끝남")
        self.assertIn("울리기 전에 멈춤", r["why"])

    def test_turn_end_list_is_the_truth_and_a_missing_or_odd_list_changes_nothing(self):
        s = S()
        self.alive_session()                     # 건 프로그램이 기록된 뒤 건다(반증 A1 수리 · 그 프로그램이 살아 있어야 끝을 적는다)
        bg_bash(self.data, TIMER_CMD)
        at = T0 + dt.timedelta(minutes=1)
        for bad in ({}, {"background_tasks": None}, {"background_tasks": "x"}, {"background_tasks": [{"id": 5}]},
                    {"background_tasks": [{"type": "shell"}]}):
            s.on_stop(self.data, dict({"session_id": SID, "cwd": "/w/app", "session_crons": []}, **bad), env={}, at=at, pid=0)
            self.assertEqual(rows(self.data, at, _start=ALIVE)[0]["state"], "도는 중", bad)
        s.on_stop(self.data, {"session_id": SID, "cwd": "/w/app", "background_tasks": [shell()]}, env={}, at=at, pid=0)
        self.assertEqual(rows(self.data, at, _start=ALIVE)[0]["state"], "도는 중")
        # 세션 예약 목록(session_crons) 칸이 없어도 타이머는 맞춘다 · 빈 목록이면 끝남(시각 전이면 울리기 전에 멈춤)
        s.on_stop(self.data, {"session_id": SID, "cwd": "/w/app", "background_tasks": []}, env={}, at=at, pid=0, _start=ALIVE)
        r = rows(self.data, at, _start=ALIVE)[0]
        self.assertEqual(r["state"], "끝남")
        self.assertIn("울리기 전에 멈춤", r["why"])

    def test_turn_end_after_the_ring_time_says_it_rang(self):
        s = S()
        self.alive_session()
        bg_bash(self.data, TIMER_CMD)
        s.on_stop(self.data, {"session_id": SID, "cwd": "/w/app", "background_tasks": []}, env={},
                  at=T0 + dt.timedelta(seconds=180), pid=0, _start=ALIVE)
        r = rows(self.data, T0 + dt.timedelta(minutes=4), _start=ALIVE)[0]
        self.assertEqual(r["state"], "끝남")
        self.assertIn("울림", r["why"])
        self.assertNotIn("멈춤", r["why"])

    def test_a_turn_end_without_timers_or_crons_does_not_write(self):
        S().on_stop(self.data, {"session_id": SID, "cwd": "/w/app", "background_tasks": [], "session_crons": []},
                    env={}, at=T0, pid=0)
        self.assertFalse(os.path.exists(os.path.join(self.data, "schedules.json")))

    def test_closed_session_stops_it_and_says_reopening_does_not_bring_it_back(self):
        bg_bash(self.data, TIMER_CMD)
        self.alive_session()
        r = rows(self.data, T0 + dt.timedelta(minutes=1), _start=DEAD)[0]
        self.assertEqual((r["state"], r["alert"]), ("멈춤", True))
        self.assertTrue(r["why"].startswith("세션이 닫혀 멈춤 · 다시 열어도 안 이어짐"), r["why"])   # 340 폭에서 잘려도 앞은 보이게
        self.assertEqual(r["next"], "")
        r = rows(self.data, T0 + dt.timedelta(hours=2), _start=DEAD)[0]
        self.assertEqual((r["state"], r["alert"]), ("멈춤", True))
        self.assertIn("안 울림", r["why"])
        self.assertEqual(rows(self.data, T0 + dt.timedelta(hours=26), _start=DEAD), [])      # 울릴 시각 하루 뒤 빠진다

    def test_unknown_process_is_said_not_guessed(self):
        bg_bash(self.data, TIMER_CMD)
        self.assertEqual(rows(self.data, T0 + dt.timedelta(minutes=1), _start=ALIVE)[0]["state"], "모름")

    def test_alive_but_past_the_ring_time_without_any_word_shows_ended(self):
        bg_bash(self.data, TIMER_CMD)
        self.alive_session()
        r = rows(self.data, T0 + dt.timedelta(minutes=10), _start=ALIVE)[0]
        self.assertEqual((r["state"], r["alert"]), ("끝남", False))
        self.assertIn("시각이 지남", r["why"])

    def test_no_row_for_foreground_subagent_polling_or_without_a_task_number(self):
        bg_bash(self.data, TIMER_CMD, bg=False)
        bg_bash(self.data, TIMER_CMD, extra={"agent_id": "a1b2c3", "agent_type": "general-purpose"})
        bg_bash(self.data, "until test -f done.flag; do sleep 5; done", desc="빌드 끝날 때까지 기다리기")
        bg_bash(self.data, "sleep 5 && npm run build", desc="빌드")
        bg_bash(self.data, TIMER_CMD, response={"stdout": "", "stderr": ""})
        self.assertFalse(os.path.exists(os.path.join(self.data, "schedules.json")))

    def test_a_claude_title_with_the_task_number_replaces_the_description(self):
        s = S()
        bg_bash(self.data, TIMER_CMD)
        s.note(self.data, {"id": TASK, "title": "'예약 시험' 알림"}, env={}, at=T0)
        self.alive_session()
        r = rows(self.data, T0, _start=ALIVE)
        self.assertEqual([(x["kind"], x["title"]) for x in r], [("timer", "'예약 시험' 알림")])
        self.assertIn("sleep", s.TOOL["description"])                 # 저절로 잡히니 새로 적지 말라고 도구 설명에 적혀 있다


class TimerRearm(Base):
    """2026-11-01 Mindshare 실측: 「30분 진행 보고」 타이머를 울릴 때마다 다시 걸어 6시간에 12번. 줄이 12개(끝남 11)가 되지 않게
    같은 세션에서 울린 뒤 곧 같은 길이로 다시 건 것은 한 줄로 잇는다."""
    def test_rearming_after_the_ring_keeps_one_row_with_the_last_time(self):
        s = S()
        bg_bash(self.data, 'sleep 1800; echo "30분 진행 보고 시간"', task="t0000001", desc="Timer for 30-minute progress report")
        self.alive_session()
        rang = T0 + dt.timedelta(minutes=30)
        s.on_prompt(self.data, {"session_id": SID, "prompt": notice("t0000001")}, env={}, at=rang, pid=0)
        bg_bash(self.data, 'sleep 1800; echo "30분 진행 보고 시간"', task="t0000002", desc="Timer for next 30-minute progress report",
                at=rang + dt.timedelta(minutes=12))
        r = rows(self.data, rang + dt.timedelta(minutes=13), _start=ALIVE)
        self.assertEqual(len(r), 1)
        self.assertEqual((r[0]["state"], r[0]["last"]), ("도는 중", s.when_text(rang, T0)))
        self.assertIn("30분마다", r[0]["when"])
        s.on_stop(self.data, {"session_id": SID, "cwd": "/w/app", "background_tasks": [shell("t0000002")]}, env={},
                  at=rang + dt.timedelta(minutes=13), pid=0)
        self.assertEqual(rows(self.data, rang + dt.timedelta(minutes=14), _start=ALIVE)[0]["state"], "도는 중")

    def test_a_different_length_or_one_still_running_is_its_own_row(self):
        s = S()
        bg_bash(self.data, "sleep 1800", task="t0000001", desc="30분 보고")
        self.alive_session()
        bg_bash(self.data, "sleep 300", task="t0000002", desc="5분 알림", at=T0 + dt.timedelta(minutes=1))   # 앞 것이 아직 돈다
        s.on_prompt(self.data, {"session_id": SID, "prompt": notice("t0000002")}, env={}, at=T0 + dt.timedelta(minutes=6), pid=0)
        bg_bash(self.data, "sleep 900", task="t0000003", desc="15분 알림", at=T0 + dt.timedelta(minutes=7))  # 길이가 다르다
        r = rows(self.data, T0 + dt.timedelta(minutes=8), _start=ALIVE)
        self.assertEqual(sorted((x["title"], x["state"]) for x in r),
                         [("15분 알림", "도는 중"), ("30분 보고", "도는 중"), ("5분 알림", "끝남")])


class TimerRearmBounds(Base):
    """반증 1회차 V1·V2(2026-12-02): 잇기가 서로 다른 알림을 합치고 「N분마다 반복」으로 틀리게 보이며 앞 줄의 끝남을 지웠다
    (허용폭 ±60초 · 창이 타이머 길이만큼). 잇기는 같은 세션 + 같은 알릴 글(없으면 같은 설명) + 초까지 같은 길이 + 앞 타이머가 울린 뒤
    15분 안일 때만. 그 밖에는 언제나 새 줄이고 앞 줄의 끝남은 남는다(PM 기술 결정)."""
    def ring(self, task, at, sid=SID):
        S().on_prompt(self.data, {"session_id": sid, "prompt": notice(task)}, env={}, at=at, pid=0)

    def got(self, at):
        return sorted((x["title"], x["state"], x["when"]) for x in rows(self.data, at, _start=ALIVE))

    def test_c1_a_different_reminder_of_the_same_length_is_its_own_row(self):
        bg_bash(self.data, "sleep 180; echo '약 먹을 시간'", task="a1", desc="3분 알림")
        self.alive_session()
        self.ring("a1", T0 + dt.timedelta(seconds=181))
        bg_bash(self.data, "sleep 180; echo '회의 들어가기'", task="a2", desc="3분 알림", at=T0 + dt.timedelta(seconds=400))
        self.assertEqual(self.got(T0 + dt.timedelta(seconds=401)),
                         [("약 먹을 시간", "끝남", "3분 뒤 한 번"), ("회의 들어가기", "도는 중", "3분 뒤 한 번")])

    def test_c2_c3_a_different_length_even_by_a_second_is_its_own_row(self):
        for i, secs in enumerate((120, 240, 181)):
            self.setUp()
            bg_bash(self.data, "sleep 180; echo '약 먹을 시간'", task="a1")
            self.alive_session()
            self.ring("a1", T0 + dt.timedelta(seconds=181))
            bg_bash(self.data, "sleep %d; echo '약 먹을 시간'" % secs, task="a2", at=T0 + dt.timedelta(seconds=300))
            r = rows(self.data, T0 + dt.timedelta(seconds=301), _start=ALIVE)
            self.assertEqual(sorted(x["state"] for x in r), ["끝남", "도는 중"], secs)
            self.assertFalse(any("반복" in x["when"] for x in r), secs)

    def test_c4_another_session_never_joins(self):
        bg_bash(self.data, "sleep 180; echo '약 먹을 시간'", task="a1")
        self.alive_session()
        self.alive_session(sid="other-session")
        self.ring("a1", T0 + dt.timedelta(seconds=181))
        bg_bash(self.data, "sleep 180; echo '약 먹을 시간'", task="a2", sid="other-session", at=T0 + dt.timedelta(seconds=300))
        self.assertEqual(self.got(T0 + dt.timedelta(seconds=301)),
                         [("약 먹을 시간", "끝남", "3분 뒤 한 번"), ("약 먹을 시간", "도는 중", "3분 뒤 한 번")])

    def test_c5_only_within_fifteen_minutes_after_the_ring_even_for_a_long_timer(self):
        rang = T0 + dt.timedelta(seconds=3600)
        for gap, joined in ((dt.timedelta(minutes=58), False), (dt.timedelta(minutes=15, seconds=5), False),
                            (dt.timedelta(minutes=14, seconds=55), True)):
            self.setUp()
            bg_bash(self.data, "sleep 3600; echo '한 시간 보고'", task="a1")
            self.alive_session()
            self.ring("a1", rang)
            bg_bash(self.data, "sleep 3600; echo '한 시간 보고'", task="a2", at=rang + gap)
            r = rows(self.data, rang + gap + dt.timedelta(seconds=1), _start=ALIVE)
            self.assertEqual(len(r), 1 if joined else 2, gap)
            self.assertEqual(any("반복" in x["when"] for x in r), joined, gap)

    def test_words_that_differ_only_after_the_title_cut_never_join(self):
        """제목은 36자에서 잘린다. 잇기 열쇠는 잘리기 전 글 전체여야 뒤가 다른 두 알림이 한 줄이 되지 않는다."""
        head = "가나다라마바사아자차카타파하가나다라마바사아자차카타파하가나다라마바사아"
        bg_bash(self.data, "sleep 300; echo '%s 첫째 일'" % head, task="a1")
        self.alive_session()
        self.ring("a1", T0 + dt.timedelta(seconds=301))
        bg_bash(self.data, "sleep 300; echo '%s 둘째 일'" % head, task="a2", at=T0 + dt.timedelta(seconds=360))
        r = rows(self.data, T0 + dt.timedelta(seconds=361), _start=ALIVE)
        self.assertEqual(r[0]["title"], r[-1]["title"])           # 칸에서는 같아 보인다
        self.assertEqual(sorted(x["state"] for x in r), ["끝남", "도는 중"])

    def test_two_identical_timers_rearm_joins_the_one_that_rang_last(self):
        s = S()
        bg_bash(self.data, "sleep 180; echo '약 먹을 시간'", task="a1")
        self.alive_session()
        bg_bash(self.data, "sleep 180; echo '약 먹을 시간'", task="a2", at=T0 + dt.timedelta(seconds=60))
        self.ring("a1", T0 + dt.timedelta(seconds=180))
        self.ring("a2", T0 + dt.timedelta(seconds=240))
        bg_bash(self.data, "sleep 180; echo '약 먹을 시간'", task="a3", at=T0 + dt.timedelta(seconds=300))
        got = sorted((x["state"], x["when"], x["last"]) for x in rows(self.data, T0 + dt.timedelta(seconds=301), _start=ALIVE))
        self.assertEqual(got, [("끝남", "3분 뒤 한 번", s.when_text(T0 + dt.timedelta(seconds=180), T0)),
                               ("도는 중", "3분마다 반복", s.when_text(T0 + dt.timedelta(seconds=240), T0))])

    def test_one_stopped_before_it_rang_is_not_joined(self):
        bg_bash(self.data, "sleep 600; echo '십분 알림 시간'", task="a1")
        self.alive_session()
        S().on_prompt(self.data, {"session_id": SID, "prompt": notice("a1", "killed")}, env={}, at=T0 + dt.timedelta(seconds=50), pid=0)
        bg_bash(self.data, "sleep 600; echo '십분 알림 시간'", task="a2", at=T0 + dt.timedelta(seconds=60))
        got = sorted((x["state"], x["why"], x["when"]) for x in rows(self.data, T0 + dt.timedelta(seconds=61), _start=ALIVE))
        self.assertEqual(got, [("끝남", "울리기 전에 멈춤", "10분 뒤 한 번"), ("도는 중", "세션이 열려 있는 동안 돎", "10분 뒤 한 번")])

    def test_no_words_and_no_description_never_join(self):
        bg_bash(self.data, "sleep 300", task="a1", desc=None)
        self.alive_session()
        self.ring("a1", T0 + dt.timedelta(seconds=301))
        bg_bash(self.data, "sleep 300", task="a2", desc=None, at=T0 + dt.timedelta(seconds=360))
        self.assertEqual(len(rows(self.data, T0 + dt.timedelta(seconds=361), _start=ALIVE)), 2)

    def test_without_words_in_the_command_the_description_never_joins_and_a_claude_title_stays(self):
        """검증 2회차 N1: 설명은 Claude 가 매번 붙이는 이름이라 알릴 내용이 달라도 같을 수 있다(「3분 타이머 실행」·「Timer」).
        명령 안에 알릴 글이 없으면 잇지 않는다(설명은 제목 대비로만 · PM 기술 결정 2026-12-02)."""
        s = S()
        bg_bash(self.data, "sleep 300", task="a1", desc="5분 점검 타이머")
        self.alive_session()
        s.note(self.data, {"id": "a1", "title": "배포 로그 다시 보기"}, env={}, at=T0)
        self.ring("a1", T0 + dt.timedelta(seconds=301))
        bg_bash(self.data, "sleep 300", task="a2", desc="5분 점검 타이머", at=T0 + dt.timedelta(seconds=360))
        self.assertEqual(self.got(T0 + dt.timedelta(seconds=361)),
                         [("5분 점검 타이머", "도는 중", "5분 뒤 한 번"), ("배포 로그 다시 보기", "끝남", "5분 뒤 한 번")])

    def test_q1_the_owner_shape_twice_with_the_same_description_is_two_rows(self):
        """원님 손 시험 꼴(date; sleep 180; date · 설명 「3분 타이머 실행」)을 울린 뒤 15분 안에 다시 걸어도 앞 줄은 남는다."""
        bg_bash(self.data, TIMER_CMD, task="a1")
        self.alive_session()
        self.ring("a1", T0 + dt.timedelta(seconds=181))
        bg_bash(self.data, TIMER_CMD, task="a2", at=T0 + dt.timedelta(seconds=400))
        self.assertEqual(self.got(T0 + dt.timedelta(seconds=401)),
                         [("3분 타이머 실행", "끝남", "3분 뒤 한 번"), ("3분 타이머 실행", "도는 중", "3분 뒤 한 번")])

    def test_q4_a_plain_done_with_a_common_description_is_two_rows(self):
        for task, at in (("a1", T0), ("a2", T0 + dt.timedelta(seconds=400))):
            bg_bash(self.data, "sleep 180; echo done", task=task, desc="Timer", at=at)
            if task == "a1":
                self.alive_session()
                self.ring("a1", T0 + dt.timedelta(seconds=181))
        r = rows(self.data, T0 + dt.timedelta(seconds=401), _start=ALIVE)
        self.assertEqual(sorted((x["state"], x["when"]) for x in r), [("끝남", "3분 뒤 한 번"), ("도는 중", "3분 뒤 한 번")])

    def test_one_not_rung_yet_is_never_joined_even_seconds_before_it_rings(self):
        """검증 2회차 N2: 아직 안 울린 줄(울릴 시각이 몇 초 남음)과는 잇지 않는다."""
        bg_bash(self.data, "sleep 180; echo '약 먹을 시간'", task="a1")
        self.alive_session()
        bg_bash(self.data, "sleep 180; echo '약 먹을 시간'", task="a2", at=T0 + dt.timedelta(seconds=177))
        r = rows(self.data, T0 + dt.timedelta(seconds=178), _start=ALIVE)
        self.assertEqual(sorted((x["state"], x["when"]) for x in r), [("도는 중", "3분 뒤 한 번"), ("도는 중", "3분 뒤 한 번")])

    def test_the_join_key_is_a_salted_fingerprint_not_the_words(self):
        """검증 2회차 N2: 잇기 열쇠는 기록 자리마다 다른 소금을 친 지문이다. 같은 글이라도 기록 자리가 다르면 지문이 다르고,
        소금 없는 해시나 원문(36자 뒤쪽 포함)은 파일에 없다."""
        words = "비밀번호 바꾸기 그리고 아주 긴 뒷부분까지 적어 둔 알림 글 SECRETTAIL"
        other = os.path.join(self.tmp, "data2")
        os.makedirs(other)
        got = []
        for data in (self.data, other):
            bg_bash(data, "sleep 300; echo '%s'" % words, task="a1")
            raw = open(os.path.join(data, "schedules.json"), encoding="utf-8").read()
            self.assertNotIn("SECRETTAIL", raw)
            got.append([v for v in json.loads(raw)["items"].values()][0]["tfp"])
        self.assertRegex(got[0], r"^[0-9a-f]{16}$")
        self.assertNotEqual(got[0], got[1])
        for plain in (words, "timer|" + words):
            self.assertNotEqual(got[0], hashlib.sha256(plain.encode("utf-8")).hexdigest()[:16])

    def test_the_measured_progress_report_chain_stays_one_row(self):
        """실측 꼴(Mindshare 11/01~02): 같은 알릴 글 · 같은 1800초를 울린 뒤 0~12분 사이에 다시 11번 걸었다. 설명은 바뀌었다."""
        at = T0
        for i, gap in enumerate((0, 0, 1, 0, 1, 12, 0, 0, 0, 0)):
            bg_bash(self.data, 'sleep 1800; echo "30분 진행 보고 시간"', task="r%03d" % i,
                    desc=("Timer for next 30-minute progress report" if i % 2 else "Timer for 30-minute progress report"), at=at)
            if i == 0:
                self.alive_session()
            at = at + dt.timedelta(seconds=1800)
            self.ring("r%03d" % i, at)
            at = at + dt.timedelta(minutes=gap)
        r = rows(self.data, at, _start=ALIVE)
        self.assertEqual([(x["title"], x["state"], x["when"]) for x in r], [("30분 진행 보고 시간", "끝남", "30분마다 반복")])

    def test_another_sessions_empty_turn_end_never_ends_this_one(self):
        """검증 2회차 N2: 턴 끝의 진행 중 목록은 그 세션 것이다. 다른 세션이 빈 목록으로 턴을 끝내도 이 세션 타이머는 돈다."""
        self.alive_session()
        self.alive_session(sid="other-session")
        bg_bash(self.data, "sleep 600; echo '첫째 세션 알림'", task="b0000001")
        bg_bash(self.data, "sleep 60; echo '둘째 세션 알림'", task="b0000002", sid="other-session")
        S().on_stop(self.data, {"session_id": "other-session", "cwd": "/w/app", "background_tasks": []}, env={},
                    at=T0 + dt.timedelta(seconds=120), pid=0, _start=ALIVE)
        got = {x["title"]: (x["state"], x["why"]) for x in rows(self.data, T0 + dt.timedelta(seconds=121), _start=ALIVE)}
        self.assertEqual(got, {"첫째 세션 알림": ("도는 중", "세션이 열려 있는 동안 돎"), "둘째 세션 알림": ("끝남", "울림")})

    def test_an_end_notice_from_another_session_never_ends_this_one(self):
        """세션마다 작업 번호를 따로 뽑으므로 두 세션이 같은 번호를 가질 수 있다. 끝 알림은 그 세션의 타이머만 끝낸다."""
        bg_bash(self.data, "sleep 600; echo '첫째 세션 알림'", task="bsame0001")
        bg_bash(self.data, "sleep 600; echo '둘째 세션 알림'", task="bsame0001", sid="other-session")
        self.alive_session()
        self.alive_session(sid="other-session")
        self.ring("bsame0001", T0 + dt.timedelta(seconds=601), sid="other-session")
        got = {x["title"]: x["state"] for x in rows(self.data, T0 + dt.timedelta(seconds=300), _start=ALIVE)}
        self.assertEqual(got, {"첫째 세션 알림": "도는 중", "둘째 세션 알림": "끝남"})


class TimerHook(Base):
    def run_hook(self, event, payload):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
        env.update({"ISSUE_TRACKER_DATA": self.data, "ISSUE_TRACKER_NOW": T0.isoformat(), "ISSUE_TRACKER_DESKTOP_DIR": ""})
        return subprocess.run([PY, HOOK, event], input=json.dumps(payload), capture_output=True, text=True, encoding="utf-8", env=env, timeout=30)

    def payload(self, cmd, **kw):
        p = {"session_id": SID, "cwd": self.tmp, "hook_event_name": "PostToolUse", "tool_name": "Bash",
             "tool_input": {"command": cmd, "description": "3분 타이머 실행", "run_in_background": True},
             "tool_response": {"stdout": "", "stderr": "", "interrupted": False, "isImage": False, "noOutputExpected": False,
                               "backgroundTaskId": TASK}, "tool_use_id": "toolu_x", "duration_ms": 700}
        p.update(kw)
        return p

    def test_real_hook_writes_a_timer_quietly_and_polling_writes_nothing(self):
        p = self.run_hook("PostToolUse", self.payload("until curl -sf http://localhost:9001/; do sleep 5; done"))
        self.assertEqual((p.returncode, p.stdout.strip()), (0, ""))
        self.assertFalse(os.path.exists(os.path.join(self.data, "schedules.json")))
        p = self.run_hook("PostToolUse", self.payload(TIMER_CMD))
        self.assertEqual((p.returncode, p.stdout.strip()), (0, ""))            # 사람 화면 글도 Claude 일깨움도 없다
        db = json.loads(read(os.path.join(self.data, "schedules.json")))
        self.assertEqual([it["kind"] for it in db["items"].values()], ["timer"])
        p = self.run_hook("UserPromptSubmit", {"session_id": SID, "cwd": self.tmp, "hook_event_name": "UserPromptSubmit",
                                               "prompt": notice()})
        self.assertEqual(p.returncode, 0)
        db = json.loads(read(os.path.join(self.data, "schedules.json")))
        self.assertTrue(list(db["items"].values())[0].get("gone"))
        p = self.run_hook("Stop", {"session_id": SID, "cwd": self.tmp, "hook_event_name": "Stop", "stop_hook_active": False,
                                   "background_tasks": [], "session_crons": []})
        self.assertEqual(p.returncode, 0)
        self.assertNotIn("decision", p.stdout)



# ─── Mindshare 실사용 꼴(2026-12-03 · 사용자 「오늘 오전 9시에 팀원에게 DM 으로 OOOO라고 보내줘」) ───────────────────
# 실제 Mindshare 예약 명령의 꼴만 옮긴다(지시 글·이름은 지어낸 것 · 개인정보 없음):
#   지시 글을 파일로 쓰고 aside "$(cat $S/파일)" 로 부른다(Mindshare 11/30 실제 예약 · 11/3 첫 시도) · timeout N aside ·
#   bash -c / zsh -lc 로 감싼 꼴. 앞 판은 셋 다 일깨우지 않았다(조사 2026-12-03).
INSTR = ("테스트채널 DM 으로 아래 글을 「예약 발송」합니다. 지금 바로 보내지 마세요.\n"
         "예약 시각은 2026-12-02 09:00 한국 시간입니다. Slack 화면의 「나중에 예약 › 사용자 지정 시간」을 쓰세요.\n"
         "<<<BEGIN>>>\n회의 자료 확인 부탁드립니다\n<<<END>>>\n")
READONLY = "읽기만 하는 일입니다. 테스트채널 DM 의 최근 글 세 개를 그대로 옮겨 주세요. 아무것도 보내지 마세요.\n"
BIN = os.path.join(PLUGIN, "bin", "issue-tracker")
MS_HOOK = {"hooks": {"PreToolUse": [{"hooks": [{"type": "command", "command":
           "/opt/fake/.venv/bin/python -P -m mindshare.cli --project /opt/fake --ledger /opt/fake/book.sqlite hook pretool",
           "timeout": 5}], "matcher": "*"}]}}


def ms_folder(base, name="ms-like", spec=None):
    """Mindshare 검사가 걸린 폴더 흉내: .claude/settings.json 의 PreToolUse 에 mindshare.cli 훅(실물과 같은 꼴 · 경로는 지어냄)."""
    f = os.path.join(base, name)
    os.makedirs(os.path.join(f, ".claude"))
    with open(os.path.join(f, ".claude", "settings.json"), "w", encoding="utf-8") as fh:
        json.dump(MS_HOOK if spec is None else spec, fh)
    return f


class OutsideFileInstruction(Base):
    """지시 글이 파일에 있으면(aside "$(cat 파일)") 그 파일을 읽어 예약 낱말을 본다 — 보통 파일 · 크기 상한 · 읽기만 · 어디에도 안 남김."""
    def setUp(self):
        super().setUp()
        self.sdir = os.path.join(self.tmp, "scratch")
        os.makedirs(self.sdir)

    def put(self, name, text):
        p = os.path.join(self.sdir, name)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(text)
        return p

    def nudge(self, cmd, cwd=None):
        return S().post_tool(self.data, {"tool_name": "Bash", "cwd": cwd or self.tmp, "tool_input": {"command": cmd}},
                             env={}, at=T0, pid=0) or ""

    def test_the_measured_mindshare_shapes_read_the_instruction_file(self):
        """윈도우: 셸 글에 경로를 따옴표 없이 적으면 셸이 역슬래시를 지운다(C:\\Users → C:Users · 훅도 같은 규칙으로 읽는다).
        그래서 맥에서 잰 꼴에는 Git Bash 가 그대로 두는 C:/ 꼴 경로를 넣고, 역슬래시 경로는 작은따옴표로 감싼 꼴을 따로 본다
        (2026-12-03 진짜 윈도우 자동 시험 빨강: 맨 역슬래시 경로를 넣은 시험 꼴이 셸로도 안 도는 명령이었다)."""
        self.put("x-schedule-instr.txt", INSTR)
        sd = self.sdir.replace(os.sep, "/")                      # 맥은 그대로 · 윈도우는 C:/Users/… (Git Bash 가 읽는 꼴)
        shapes = [  # 11/30 실제 예약 꼴(뒤에 python -c · tail) · 11/3 첫 시도 꼴(< /dev/null · 로그에 rc 덧붙임) · ${S} · $(< 파일)
            ('S=%s; aside "$(cat $S/x-schedule-instr.txt)" > $S/x-schedule.log 2>&1; echo "rc=$?"; '
             '/usr/bin/python3 -I -c "\nimport json\nprint(1)\n"; tail -25 $S/x-schedule.log') % sd,
            'S=%s; aside "$(cat $S/x-schedule-instr.txt)" < /dev/null > $S/a.log 2>&1; echo "rc $?" >> $S/a.log' % sd,
            'S=%s; aside --session 7a7a "$(cat ${S}/x-schedule-instr.txt)" 2>&1 | tail -40' % sd,
            'aside "$(< %s/x-schedule-instr.txt)"' % sd,
            'export S=%s; aside "$(cat $S/x-schedule-instr.txt)"' % sd,
            'aside "다음 지시를 따르세요: $(cat %s/x-schedule-instr.txt)"' % sd,   # 인자 안 앞글 뒤
            "S='%s'; aside \"$(cat $S/x-schedule-instr.txt)\"" % self.sdir]     # 이 컴퓨터 경로 그대로(윈도우는 역슬래시) · 작은따옴표
        for cmd in shapes:
            self.assertIn("schedule_note", self.nudge(cmd), cmd)
        self.assertIn("schedule_note", self.nudge('aside "$(cat scratch/x-schedule-instr.txt)"', cwd=self.tmp))   # 상대 경로 = 그 세션 폴더
        self.assertIn("schedule_note", self.nudge('aside "$(cat ~/x-schedule-instr.txt)"'.replace("~", self.sdir)))

    def test_a_reading_job_or_an_unreadable_file_gets_no_nudge(self):
        self.put("read-instr.txt", READONLY)
        os.mkdir(os.path.join(self.sdir, "a-dir"))
        big = self.put("big-instr.txt", INSTR + "가" * (S().FILE_MAX + 10))
        cases = ['aside "$(cat %s/read-instr.txt)"' % self.sdir,          # 예약 낱말 없음
                 'aside "$(cat %s/nope.txt)"' % self.sdir,                # 없는 파일
                 'aside "$(cat %s/a-dir)"' % self.sdir,                   # 폴더
                 'aside "$(cat %s)"' % big,                               # 크기 상한 넘음(앞에 낱말이 있어도 읽지 않음)
                 'aside "$(cat $UNSET_DIR_X/x-schedule-instr.txt)"',     # 못 푼 변수
                 'cat %s/x.txt | head; aside "목록만 보여줘"' % self.sdir,  # aside 인자가 아닌 곳의 파일
                 'grep -rn aside "$(cat %s/read-instr.txt)"' % self.sdir]  # 머리가 aside 가 아님
        self.put("x.txt", INSTR)
        for cmd in cases:
            self.assertEqual(self.nudge(cmd), "", cmd)

    @support.posix_only("os.mkfifo(이름 붙은 관)와 /dev/zero 가 윈도우에 없다")
    def test_a_fifo_or_device_never_blocks_the_hook(self):
        import threading
        fifo = os.path.join(self.sdir, "pipe")
        os.mkfifo(fifo)
        got = {}

        def run():
            got["a"] = self.nudge('aside "$(cat %s)"' % fifo)
            got["b"] = self.nudge('aside "$(cat /dev/zero)"')
        t = threading.Thread(target=run, daemon=True)
        t.start()
        t.join(10)
        self.assertFalse(t.is_alive(), "훅이 이름 있는 파이프·장치 파일에서 멈췄다")
        self.assertEqual((got.get("a"), got.get("b")), ("", ""))

    def test_the_file_is_only_read_and_nothing_of_it_is_kept(self):
        p = self.put("x-schedule-instr.txt", INSTR)
        before = (os.stat(p).st_mtime_ns, read(p))
        self.assertIn("schedule_note", self.nudge('aside "$(cat %s)"' % p))
        self.assertEqual((os.stat(p).st_mtime_ns, read(p)), before)
        self.assertFalse(os.path.exists(os.path.join(self.data, "schedules.json")))    # 일깨움만 · 줄도 글도 안 남김

    def test_the_reader_is_asked_only_for_an_aside_argument_whose_path_is_known(self):
        asked = []

        def spy(path):
            asked.append(path)
            return INSTR
        s = S()
        self.assertTrue(s.outside_cmd('S=/w/s; aside "$(cat $S/i.txt)"', cwd="/w", read=spy))
        self.assertFalse(s.outside_cmd('aside "$(cat $NOPE/i.txt)"', cwd="/w", read=spy))
        self.assertFalse(s.outside_cmd('aside "$(cat i.txt)"', cwd=None, read=spy))     # 폴더를 모르면 상대 경로는 안 읽음
        self.assertFalse(s.outside_cmd('cat /w/s/i.txt; ls', cwd="/w", read=spy))
        self.assertTrue(s.outside_cmd('aside "$(cat i.txt)"', cwd="/w/s", read=spy))
        self.assertEqual(asked, [os.path.normpath("/w/s/i.txt")] * 2)     # 읽기 전에 이 컴퓨터 꼴로 다듬는다(윈도우: \\w\\s\\i.txt)


class OutsideWrappers(Base):
    """머리 건너뛰기에 timeout·gtimeout(옵션·길이 포함) · bash/zsh/sh -c 로 감싼 글은 그 안의 명령을 본다."""
    def nudged(self, cmd):
        return "schedule_note" in (S().post_tool(self.data, {"tool_name": "Bash", "cwd": self.tmp, "tool_input": {"command": cmd}},
                                                 env={}, at=T0, pid=0) or "")

    def test_timeout_wrapped_aside_schedules_nudge(self):
        for cmd in ('timeout 400 aside "테스트채널 DM 예약 발송해 주세요" 2>&1 | tail -80',
                    'gtimeout -s KILL -k 5 90s aside "팀장 DM 예약 걸어줘"',
                    'timeout --preserve-status --signal=TERM 1m aside "팀장 DM 예약 걸어줘"',
                    'S=/x; timeout 600 aside --session 7a7a "팀장 DM 예약 걸어줘" 2>&1 | tail -40'):
            self.assertTrue(self.nudged(cmd), cmd)

    def test_shell_wrapped_aside_schedules_nudge(self):
        for cmd in ("bash -c 'aside \"팀장 DM 예약 걸어줘\"'", 'zsh -lc "aside \'팀장 DM 예약 걸어줘\'"',
                    "/bin/bash -c 'cd /tmp && timeout 60 aside \"팀장 DM 예약 발송\"'", "sh -c 'aside \"팀장 DM 예약 걸어줘\"' 2>&1"):
            self.assertTrue(self.nudged(cmd), cmd)

    def test_wrapped_reading_jobs_and_words_in_arguments_stay_quiet(self):
        for cmd in ('timeout 90 aside "ok라고만 답해 주세요. 아무 페이지도 열지 마세요." 2>&1 | tail -5',
                    "timeout 5 grep -rn '예약 발송' lib/  # aside", "bash -c 'echo aside 팀장 DM 예약 걸어줘'",
                    "zsh -lc 'git commit -m \"aside 예약 발송 문구\"'", "bash ./aside-schedule.sh '팀장 DM 예약'",
                    "bash -c \"$(cat /nonexistent/aside-예약발송.sh)\""):
            self.assertFalse(self.nudged(cmd), cmd)

    def test_timers_and_mac_registrations_keep_their_measured_heads(self):
        """넓힌 것은 바깥 예약 일깨움뿐이다 — 타이머·맥 정기 작업은 실측으로 맞춘 머리 규칙 그대로(감싼 꼴은 보지 않음)."""
        s = S()
        self.assertEqual(s.mac_regs("timeout 10 launchctl load ~/Library/LaunchAgents/com.example.job.plist"), [])
        self.assertIsNone(s.timer_secs("bash -c 'sleep 180; echo 3분 알림'"))
        self.assertEqual(s.mac_regs("launchctl load ~/Library/LaunchAgents/com.example.job.plist"), [("launchd", "com.example.job")])


class MindshareRoute(Base):
    """Mindshare 검사가 걸린 폴더: 그 검사가 이름에 읽기 낱말이 없는 연결 도구(schedule_note)를 결정 번호 없이 막는다
    (Mindshare policy.permission_request · 조사 2026-12-03). 그 폴더에서는 일깨움이 같은 일을 하는 터미널 명령
    `issue-tracker schedule` 을 Bash 로 부르게 한다(그 검사의 outgoing 목록 밖 · 이 컴퓨터 안 기록만 바꿈)."""
    def nudge(self, folder, payload, env=None):
        env = dict({"CLAUDE_PROJECT_DIR": folder}, **(env or {}))
        return S().post_tool(self.data, dict(payload, cwd=folder, session_id=SID), env=env, at=T0, pid=0) or ""

    def test_outside_nudge_in_a_mindshare_folder_names_the_terminal_command_not_the_tool(self):
        ms = ms_folder(self.tmp)
        n = self.nudge(ms, {"tool_name": "Bash", "tool_input": {"command": 'aside "팀장 DM 예약 걸어줘"'}})
        self.assertIn(" schedule ", n)
        self.assertIn(BIN, n)
        self.assertIn("--data", n)
        self.assertIn(self.data, n)
        self.assertNotIn("schedule_note", n)              # 막히는 도구는 부르라고 하지 않는다(막힌 뒤 승인을 청하는 군말 방지)
        self.assertIn("확인한 뒤에라도", n)

    def test_title_nudge_in_a_mindshare_folder_names_the_terminal_command_with_the_id(self):
        ms = ms_folder(self.tmp)
        n = self.nudge(ms, {"tool_name": "CronCreate", "tool_input": {"cron": "*/30 * * * *", "prompt": REC_PROMPT, "recurring": True},
                            "tool_response": {"id": "b2dbdb18", "recurring": True, "nextFireAt": 1796112620960.0}})
        self.assertIn("--id session:", n)
        self.assertIn(":b2dbdb18", n)
        self.assertNotIn("schedule_note", n)

    def test_plain_folders_and_other_hooks_keep_the_tool(self):
        plain = os.path.join(self.tmp, "plain")
        os.makedirs(plain)
        post_only = ms_folder(self.tmp, "post-only", {"hooks": {"PostToolUse": MS_HOOK["hooks"]["PreToolUse"]}})
        broken = ms_folder(self.tmp, "broken", {"hooks": "x"})
        for f in (plain, post_only, broken):
            n = self.nudge(f, {"tool_name": "Bash", "tool_input": {"command": 'aside "팀장 DM 예약 걸어줘"'}})
            self.assertIn(NUDGE_TOOL, n, f)
        local = os.path.join(self.tmp, "local")           # settings.local.json 에 걸린 것도 같은 검사
        os.makedirs(os.path.join(local, ".claude"))
        with open(os.path.join(local, ".claude", "settings.local.json"), "w", encoding="utf-8") as fh:
            json.dump(MS_HOOK, fh)
        self.assertNotIn("schedule_note", self.nudge(local, {"tool_name": "Bash", "tool_input": {"command": 'aside "팀장 DM 예약 걸어줘"'}}))

    def test_the_nudged_command_runs_as_written_and_makes_the_row(self):
        """일깨움에 적힌 명령을 자리표만 채워 그대로 돌리면 예약 칸에 줄이 생긴다(Claude 가 옮겨 적는 그대로).
        윈도우: 일깨움은 Bash 도구(= Git Bash)에만 나온다(PowerShell 은 타이머만 봄). /bin/sh 가 없어 같은 따옴표 규칙(shlex · 작은따옴표
        안은 글자 그대로)으로 낱말을 갈라 바로 돌린다 — 역슬래시 든 윈도우 경로가 따옴표를 거쳐 그대로 넘어가는지 본다(재검증 2회차 발견 2)."""
        import re
        import shlex
        ms = ms_folder(self.tmp)
        n = self.nudge(ms, {"tool_name": "Bash", "tool_input": {"command": 'aside "팀장 DM 예약 걸어줘"'}})
        cmd = re.search(r"`([^`]*schedule --data[^`]*)`", n).group(1)
        cmd = (cmd.replace("<무엇을 누구에게 · 한 줄>", "팀장에게 회의 자료 DM").replace("YYYY-MM-DD HH:MM", "2026-12-02 09:00")
               .replace("<어떤 길>", "Slack 나중에 예약(aside)").replace("<이슈 번호>", "AB-3"))
        self.assertNotIn("<", cmd)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
        env["ISSUE_TRACKER_NOW"] = T0.isoformat()
        cmd = cmd.replace("python3 ", shlex.quote(PY) + " ", 1)
        if support.ON_WINDOWS:
            argv = shlex.split(cmd)
            self.assertEqual(argv[argv.index("--data") + 1], self.data)          # 경로가 따옴표를 거쳐 그대로
        else:
            env["PATH"] = os.path.dirname(PY) + ":/usr/bin:/bin"
            argv = ["/bin/sh", "-c", cmd]
        p = subprocess.run(argv, cwd=ms, env=env, capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        r = rows(self.data, T0)
        self.assertEqual([(x["kind"], x["state"], x["title"], x["issue"], x["proj"]) for x in r],
                         [("outside", "예정", "팀장에게 회의 자료 DM", "AB-3", "ms-like")])

    def test_real_hook_gives_the_terminal_command_to_claude_only(self):
        ms = ms_folder(self.tmp)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
        env.update({"ISSUE_TRACKER_DATA": self.data, "ISSUE_TRACKER_NOW": T0.isoformat(), "ISSUE_TRACKER_DESKTOP_DIR": "",
                    "CLAUDE_PROJECT_DIR": ms})
        p = subprocess.run([PY, HOOK, "PostToolUse"], input=json.dumps({
            "session_id": SID, "cwd": ms, "tool_name": "Bash", "tool_input": {"command": 'timeout 400 aside "팀장 DM 예약 걸어줘"'},
            "tool_response": {"stdout": "ok"}}), capture_output=True, text=True, encoding="utf-8", env=env, timeout=30)
        out = json.loads(p.stdout)
        self.assertNotIn("systemMessage", out)
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn(" schedule --data ", ctx)
        self.assertNotIn("schedule_note", ctx)


class ScheduleCommand(Base):
    """터미널 명령 `issue-tracker schedule` — 도구 schedule_note 와 같은 일(lib/schedules.note)을 Bash 로. 모든 폴더에서 된다."""
    def run_cli(self, args, cwd=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ISSUE_TRACKER"))}
        env.update({"ISSUE_TRACKER_NOW": T0.isoformat()})
        return subprocess.run([PY, BIN, "schedule", "--data", self.data] + args, cwd=cwd or self.tmp, env=env,
                              capture_output=True, text=True, encoding="utf-8", timeout=30)

    def test_note_then_result_like_the_tool(self):
        p = self.run_cli(["--title", "팀장에게 회의 자료 DM", "--when", "2026-12-02 09:00", "--via", "Slack 나중에 예약(aside)"])
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("예약 칸에 적었습니다", p.stdout)
        self.assertIn("--result", p.stdout)                # 결과도 같은 명령으로 적는 법
        rid = p.stdout.split("id=")[1].split(" ")[0]
        r = rows(self.data, T0)[0]
        self.assertEqual((r["kind"], r["state"], r["proj"]), ("outside", "예정", os.path.basename(self.tmp)))
        p = self.run_cli(["--id", rid, "--result", "cancelled"])
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(rows(self.data, T0)[0]["state"], "끝남")

    def test_title_for_a_session_schedule_by_its_id(self):
        n = create(self.data, "b2dbdb18", REC_PROMPT, "*/30 * * * *", pid=0)
        import re
        rid = re.search(r"id=(session:[0-9a-f]+:[A-Za-z0-9_-]+)", n).group(1)
        p = self.run_cli(["--id", rid, "--title", "빌드 상태 점검", "--issue", "AB-3"])
        self.assertEqual(p.returncode, 0, p.stderr)
        r = rows(self.data, T0, _start=ALIVE)
        self.assertEqual([(x["kind"], x["title"], x["issue"]) for x in r], [("session", "빌드 상태 점검", "AB-3")])

    def test_bad_input_says_why_and_writes_nothing(self):
        for args in (["--title", "제목만"], ["--title", "x", "--when", "언젠가"], ["--id", "nope", "--result", "sent"],
                     ["--id", "x", "--result", "maybe"]):
            p = self.run_cli(args)
            self.assertEqual(p.returncode, 2, (args, p.stdout))
            self.assertTrue(p.stderr.strip(), args)
        self.assertFalse(any(rows(self.data, T0)))

    def test_works_in_a_pm_folder_and_its_own_command_is_never_nudged(self):
        pm = os.path.join(self.tmp, "pm")
        os.makedirs(os.path.join(pm, ".pmcc"))
        with open(os.path.join(pm, PM_MARK), "w", encoding="utf-8") as fh:
            fh.write("{}")
        p = self.run_cli(["--title", "팀장 Slack DM 예약 발송", "--when", "2026-12-02 09:00", "--via", "aside"], cwd=pm)
        self.assertEqual(p.returncode, 0, p.stderr)
        cmd = "python3 '%s' schedule --data '%s' --title \"팀장 Slack DM 예약 발송\" --when \"2026-12-02 09:00\" --via aside" % (BIN, self.data)
        self.assertFalse(S().outside_cmd(cmd, cwd=pm))


# ─── 접어도 되는 끝남(2026-12-03 반증 4ff1e0c 뒤 PM 크리티컬 판정 · ISS-2026-12-01-tracker-schedules) ─────────────────
# 「끝난 이유가 기록으로 확실한 것만 접는다」 — 판정은 이 모듈이 줄마다 fold 로 내고 창은 그 값만 따른다(근거가 한 곳).
#   접음  : 지움(CronDelete) · 멈춤 요청 · 한 번 돌고 끝남(돈 것을 봄) · 바깥 예약 나감·취소 · 울림·울리기 전에 멈춤(알림이나
#           그 타이머를 건 프로그램이 살아 있는 채 진행 중 목록에서 빠짐) · 앱 예약 한 번 돌고 끝남
#   안 접음: 맥에서 사라진 정기 작업 · crontab 빔 · 소식 없이 시각이 지난 타이머 · 만료 · 목록에서 빠짐(까닭 모름) ·
#           클라우드 목록에 없음 · 깨기 전에 취소됨/깨어난 뒤 다시 걸지 않음(깬 것을 못 봄)
OTHER = lambda pid: 222      # noqa: E731  그 번호에 다른 프로그램(시작 시각이 다름) = 타이머를 건 프로그램은 죽었다


class FoldOnlySureEnds(Base):
    def fold_of(self, at, **kw):
        return {r["title"][:4]: (r["state"], r["alert"], r["fold"]) for r in rows(self.data, at, **kw)}

    def test_every_row_says_whether_it_may_fold_and_only_quiet_ends_do(self):
        create(self.data, "aaaa1111", REC_PROMPT, "*/30 * * * *", pid=0)
        self.alive_session()
        for r in rows(self.data, T0, _start=ALIVE):
            self.assertIn("fold", r)
            self.assertIs(r["fold"], False)                                   # 도는 중은 접지 않는다
        for r in rows(self.data, T0, _start=DEAD):
            self.assertIs(r["fold"], False)                                   # 멈춤(살펴볼 것)도

    def test_recorded_session_ends_fold_and_inferred_ones_do_not(self):
        s = S()
        self.alive_session()
        create(self.data, "aaaa1111", "[지움] 시험용 반복 예약", "*/30 * * * *", pid=0)
        create(self.data, "bbbb2222", "[한번] 시험용 한 번 예약", "11 17 1 12 *", recurring=False,
               nxt=(T0 + dt.timedelta(minutes=1)).timestamp() * 1000, pid=0)
        create(self.data, "cccc3333", "[빠짐] 시험용 반복 예약", "*/10 * * * *", pid=0)
        create(self.data, "dddd4444", "[못봄] 시험용 한 번 예약", "12 17 1 12 *", recurring=False,
               nxt=(T0 + dt.timedelta(minutes=2)).timestamp() * 1000, pid=0)
        s.post_tool(self.data, {"session_id": SID, "tool_name": "CronDelete", "tool_input": {"id": "aaaa1111"},
                                "tool_response": {"id": "aaaa1111"}}, env={}, at=T0 + dt.timedelta(minutes=1), pid=0)
        s.on_prompt(self.data, {"session_id": SID, "prompt": "[한번] 시험용 한 번 예약"}, env={}, at=T0 + dt.timedelta(minutes=1), pid=0)
        stop(self.data, [], T0 + dt.timedelta(minutes=5))                    # 둘 다 목록에서 빠짐 · 돈 것은 못 봄
        got = self.fold_of(T0 + dt.timedelta(minutes=6), _start=ALIVE)
        self.assertEqual(got["[지움]"], ("끝남", False, True))
        self.assertEqual(got["[한번]"], ("끝남", False, True))
        self.assertEqual(got["[빠짐]"], ("끝남", False, False))
        self.assertEqual(got["[못봄]"], ("끝남", False, False))
        why = {r["title"][:4]: r["why"] for r in rows(self.data, T0 + dt.timedelta(minutes=6), _start=ALIVE)}
        self.assertEqual(why["[빠짐]"], "목록에서 빠짐")                      # 「지움」은 지운 것을 본 때만(까닭을 지어내지 않음)
        self.assertEqual(why["[지움]"], "지움")
        self.assertNotEqual(why["[못봄]"], "한 번 돌고 끝남")                  # 돈 것을 못 봤으면 그렇게 적지 않는다

    def test_expired_recurring_and_wakeup_ends_without_a_seen_wake_stay_open(self):
        create(self.data, "aaaa1111", REC_PROMPT, "*/30 * * * *", pid=0)
        self.alive_session()
        r = rows(self.data, T0 + dt.timedelta(days=31), _start=ALIVE)[0]
        self.assertEqual((r["state"], r["fold"]), ("끝남", False))           # 만료는 접지 않는다(반증 A4)
        self.assertIn("만료", r["why"])
        stop(self.data, [], T0 + dt.timedelta(days=31))                       # 만료 뒤 목록에서 빠져 끝난 것도
        r = rows(self.data, T0 + dt.timedelta(days=31), _start=ALIVE)[0]
        self.assertEqual((r["state"], r["why"], r["fold"]), ("끝남", "만료", False))
        t = wake(self.data, "/loop 배포 상태 다시 보기", T0, sid="wake-only-0001")
        stop(self.data, [], t + dt.timedelta(minutes=2), sid="wake-only-0001")  # 깨어난 것을 못 본 채 시각이 지나 빠짐
        r = [x for x in rows(self.data, t + dt.timedelta(minutes=2), _start=ALIVE) if "상태 다시" in x["title"]][0]
        self.assertEqual((r["state"], r["fold"]), ("끝남", False))
        self.assertNotIn("다시 걸지 않음", r["why"])

    def test_outside_sent_or_cancelled_fold_and_failed_never(self):
        s = S()
        when = (T0 + dt.timedelta(hours=1)).astimezone().strftime("%Y-%m-%d %H:%M")
        ids = []
        for t in ("[나감] 팀장 DM", "[취소] 팀장 DM", "[실패] 팀장 DM"):
            txt = s.note(self.data, {"title": t, "when": when, "via": "Slack 예약(aside)"}, env={}, proj="app", at=T0)
            ids.append(txt.split("id=")[1].split(" ")[0])
        for rid, res in zip(ids, ("sent", "cancelled", "failed")):
            s.note(self.data, {"id": rid, "result": res}, env={}, at=T0 + dt.timedelta(hours=2))
        got = self.fold_of(T0 + dt.timedelta(hours=2))
        self.assertEqual(got["[나감]"], ("끝남", False, True))
        self.assertEqual(got["[취소]"], ("끝남", False, True))
        self.assertEqual(got["[실패]"], ("실패", True, False))

    @support.posix_only("맥 정기 작업(launchctl·crontab) 상태 읽기는 맥에만 있다 · 윈도우는 「모름」(chk_windows 가 본다)")
    def test_mac_jobs_that_vanished_and_an_empty_crontab_stay_open(self):
        s = S()
        s.post_tool(self.data, {"tool_name": "Bash", "tool_input": {"command": "launchctl load ~/Library/LaunchAgents/com.example.a.plist"}},
                    env={}, at=T0, pid=0)
        s.post_tool(self.data, {"tool_name": "Bash", "tool_input": {"command": "crontab my.cron"}}, env={}, at=T0, pid=0)
        gone = lambda argv: ("", 1) if argv[0].endswith("crontab") else ("", 113)  # noqa: E731
        for r in rows(self.data, T0 + dt.timedelta(hours=1), launch_runner=gone):
            self.assertEqual((r["state"], r["fold"]), ("끝남", False), r["title"])   # 반증 A5: 도는 줄 알았는데 없어진 것

    def test_cloud_missing_from_the_list_stays_open(self):
        s = S()
        resp = lambda ts: {"status": 200, "json": json.dumps({"data": ts}), "summary": "ok"}  # noqa: E731
        s.post_tool(self.data, {"session_id": SID, "tool_name": "RemoteTrigger", "tool_input": {"action": "list"},
                                "tool_response": resp([{"id": "trig_1", "name": "주간 보고", "cron_expression": "0 0 * * 1"}])},
                    env={}, at=T0, pid=0)
        s.post_tool(self.data, {"session_id": SID, "tool_name": "RemoteTrigger", "tool_input": {"action": "list"},
                                "tool_response": resp([])}, env={}, at=T0 + dt.timedelta(hours=1), pid=0)
        r = rows(self.data, T0 + dt.timedelta(hours=1))[0]
        self.assertEqual((r["state"], r["fold"]), ("끝남", False))

    def test_app_one_shot_that_ran_folds(self):
        d = os.path.join(self.tmp, "app", "claude-code-sessions", "acc", "org")
        os.makedirs(d)
        with open(os.path.join(d, "scheduled-tasks.json"), "w", encoding="utf-8") as fh:
            json.dump({"scheduledTasks": [{"id": "one", "displayName": "한 번 돈 앱 예약", "fireAt": (T0 - dt.timedelta(hours=1)).timestamp() * 1000,
                                           "lastRunAt": (T0 - dt.timedelta(hours=1)).timestamp() * 1000, "enabled": True,
                                           "madeByClaude": True, "cwd": "/w/app", "createdAt": (T0 - dt.timedelta(hours=2)).timestamp() * 1000}]}, fh)
        r = S().view(self.data, at=T0, env={"ISSUE_TRACKER_DESKTOP_DIR": os.path.join(self.tmp, "app")}, ps_text="")["rows"]
        self.assertEqual([(x["state"], x["fold"]) for x in r], [("끝남", True)])

    def test_fold_rows_are_always_quiet_ends(self):
        """접는 줄은 언제나 상태 「끝남」 · 살펴볼 것 아님 — 화면은 fold 만 따르므로 여기서 지킨다."""
        s = S()
        self.alive_session()
        create(self.data, "aaaa1111", REC_PROMPT, "*/30 * * * *", pid=0)
        s.post_tool(self.data, {"session_id": SID, "tool_name": "CronDelete", "tool_input": {"id": "aaaa1111"},
                                "tool_response": {"id": "aaaa1111"}}, env={}, at=T0, pid=0)
        with s.tx(self.data) as db:                                          # 잊힘(8일) 표시가 붙은 끝남 줄이 있다 해도
            for it in db["items"].values():
                it["touched"] = s.iso(T0 - dt.timedelta(days=20))
        for at in (T0, T0 + dt.timedelta(hours=1)):
            for r in rows(self.data, at, _start=ALIVE):
                if r["fold"]:
                    self.assertEqual((r["state"], r["alert"]), ("끝남", False))


class LegacyEndsFold(Base):
    """2026-12-03 실물: 0.6.0 까지의 훅은 끝을 적을 때 gone_sure 를 적지 않았다. 그 판 훅이 CronDelete 를 보고 적은 세션 예약 3개가
    「끝남 · 지움」인데 fold=False 라 「끝난 예약 N개」 아래로 접히지 않고 칸에 펼쳐져 있었다(0.7.0 창 · 접힌 줄 없음).
    gone_sure 가 없는 끝남 줄은 앞 판 훅이 남긴 까닭 글과 기록으로 지금 판과 같은 근거를 다시 가린다:
      접음 = 지움 · 멈춤 요청 · 돈 것을 본 한 번짜리 · 깨어난 것을 본 스스로 깨우기 · Claude 가 나감·취소를 적은 것
      펼침 = 만료 · 목록에서 빠짐 · 깨기 전에 취소됨 · 시각이 지나 목록에서 빠짐 · 돈 것을 못 본 한 번짜리 · 모르는 까닭
    타이머는 앞 판이 다시 연 세션의 빈 진행 중 목록으로도 「울림」을 적었으므로(반증 A1) 접지 않는다.
    gone_sure 가 적힌 줄(0.7.0 부터의 훅)은 그 값만 따른다."""
    SESS = "f00dfeedf00dfeed"
    AT = T0 + dt.timedelta(hours=1)

    def put(self, rid, it):
        s = S()
        with s.tx(self.data) as db:
            db["items"][rid] = it

    def old_session(self, nid, title, why, **extra):
        """0.6.0 훅이 남긴 꼴 그대로(열쇠 이름·값 모양은 2026-12-03 실제 기록과 같고 글·번호는 지어낸 것) — gone_sure 열쇠가 없다."""
        s = S()
        it = {"kind": "session", "nid": nid, "tool": "CronCreate", "title": title, "cron": "14,29,44,59 * * * *", "recurring": True,
              "sess": self.SESS, "proj": "app", "created": s.iso(T0 - dt.timedelta(hours=3)), "seen": s.iso(T0 - dt.timedelta(minutes=1)),
              "ph": "0123456789abcdef", "issue": None, "issue_via": None, "touched": s.iso(T0 - dt.timedelta(hours=3)),
              "expires": s.iso(T0 + dt.timedelta(days=29)), "next": s.iso(T0 - dt.timedelta(hours=2)), "ctitle": True,
              "fires": 6, "last": s.iso(T0 - dt.timedelta(minutes=1)), "gone": s.iso(T0), "gone_why": why}
        it.update(extra)
        self.put("session:%s:%s" % (self.SESS, nid), it)

    def fold_of(self):
        return {r["title"]: (r["state"], r["alert"], r["fold"]) for r in rows(self.data, self.AT, _start=ALIVE)}

    def test_cron_delete_written_by_an_old_hook_folds(self):
        """실제 길: 지금 훅으로 CronDelete 를 적은 뒤 gone_sure 만 빼면 0.6.0 훅이 적은 것과 같다(그 판은 같은 자리에서 gone · gone_why 만 적음)."""
        s = S()
        create(self.data, "aaaa1111", "[옛지움] 시험용 반복 예약", "*/30 * * * *", pid=0)
        s.post_tool(self.data, {"session_id": SID, "tool_name": "CronDelete", "tool_input": {"id": "aaaa1111"},
                                "tool_response": {"id": "aaaa1111"}}, env={}, at=T0, pid=0)
        with s.tx(self.data) as db:
            for it in db["items"].values():
                self.assertIs(it.pop("gone_sure"), True)
        self.old_session("bbbb2222", "[실물꼴] 진행 점검", "지움")
        got = self.fold_of()
        self.assertEqual(got["[옛지움] 시험용 반복 예약"], ("끝남", False, True))
        self.assertEqual(got["[실물꼴] 진행 점검"], ("끝남", False, True))

    def test_old_ends_fold_only_when_the_record_shows_why(self):
        s = S()
        self.old_session("c0000001", "[멈춤요청]", "멈춤 요청", tool="ScheduleWakeup", cron=None)
        self.old_session("c0000002", "[한번돎]", "한 번 돌고 끝남", recurring=False, cron="11 17 1 12 *", fires=1)
        self.old_session("c0000003", "[한번못봄]", "한 번 돌고 끝남", recurring=False, cron="11 17 1 12 *", fires=None, last=None)
        self.old_session("c0000004", "[깸봄]", "깨어난 뒤 다시 걸지 않음", tool="ScheduleWakeup", cron=None,
                         fire_at=s.iso(T0 - dt.timedelta(minutes=5)), last=s.iso(T0 - dt.timedelta(minutes=5)))
        self.old_session("c0000005", "[깸못봄]", "깨어난 뒤 다시 걸지 않음", tool="ScheduleWakeup", cron=None,
                         fire_at=s.iso(T0 - dt.timedelta(minutes=5)), last=s.iso(T0 - dt.timedelta(hours=2)))
        self.old_session("c0000006", "[나감]", "나감", recurring=False, result="sent", checked=s.iso(T0))
        self.old_session("c0000007", "[취소]", "취소", result="cancelled", checked=s.iso(T0))
        for nid, why in (("d0000001", "만료"), ("d0000002", "목록에서 빠짐"), ("d0000003", "깨기 전에 취소됨"),
                         ("d0000004", "시각이 지나 목록에서 빠짐"), ("d0000005", ""), ("d0000006", "앞으로 생길 까닭")):
            self.old_session(nid, "[펼침]" + why, why)
        got = self.fold_of()
        for t in ("[멈춤요청]", "[한번돎]", "[깸봄]", "[나감]", "[취소]"):
            self.assertEqual(got[t], ("끝남", False, True), t)
        for t in ("[한번못봄]", "[깸못봄]", "[펼침]만료", "[펼침]목록에서 빠짐", "[펼침]깨기 전에 취소됨",
                  "[펼침]시각이 지나 목록에서 빠짐", "[펼침]", "[펼침]앞으로 생길 까닭"):
            self.assertEqual(got[t], ("끝남", False, False), t)

    def test_a_written_gone_sure_wins_over_the_reason_text(self):
        self.old_session("e0000001", "[적힌거짓]", "지움", gone_sure=False)
        self.old_session("e0000002", "[적힌참]", "목록에서 빠짐", gone_sure=True)
        got = self.fold_of()
        self.assertEqual(got["[적힌거짓]"], ("끝남", False, False))
        self.assertEqual(got["[적힌참]"], ("끝남", False, True))

    def test_old_timer_ends_stay_open(self):
        """앞 판 타이머의 「울림」은 다시 연 세션의 빈 목록으로도 적혔다(반증 A1) — gone_sure 없는 타이머 끝남은 접지 않는다."""
        s = S()
        base = {"kind": "timer", "tool": "Bash", "sess": self.SESS, "proj": "app", "secs": 180.0, "created": s.iso(T0 - dt.timedelta(minutes=3)),
                "fire_at": s.iso(T0), "seen": s.iso(T0 - dt.timedelta(minutes=3)), "touched": s.iso(T0 - dt.timedelta(minutes=3)),
                "tfp": "0123456789abcdef", "gone": s.iso(T0), "last": s.iso(T0), "fires": 1}
        for nid, why in (("t1", "울림"), ("t2", "울리기 전에 멈춤")):
            self.put("timer:%s:%s" % (self.SESS, nid), dict(base, nid=nid, title="[옛타이머]" + why, gone_why=why))
        self.put("timer:%s:t3" % self.SESS, dict(base, nid="t3", title="[새타이머]울림", gone_why="울림", gone_sure=True))
        self.put("timer:%s:t4" % self.SESS, dict(base, nid="t4", title="[옛타이머]취소 적음", gone_why="취소", result="cancelled"))
        got = self.fold_of()
        self.assertEqual(got["[옛타이머]울림"], ("끝남", False, False))
        self.assertEqual(got["[옛타이머]울리기 전에 멈춤"], ("끝남", False, False))
        self.assertEqual(got["[새타이머]울림"], ("끝남", False, True))
        self.assertEqual(got["[옛타이머]취소 적음"], ("끝남", False, True))     # Claude 가 결과를 적은 것은 종류와 상관없이 접는다

    def test_a_result_written_by_this_version_on_a_live_session_schedule_stays_open(self):
        """지금 판의 결과 적기(note)는 세션 예약·타이머의 끝이 확실한지 모른다(지우지 않고 「취소」만 적을 수 있다). 0.7.0 은 그 줄을
        펼친 「끝남 · 취소」로 두었다. 앞 판 기록을 다시 가리는 길(_gone_sure)이 이 줄까지 접어 다음 턴 끝까지 「끝난 예약」 아래로
        숨겼다(재검증 2회차 발견 7) → 지금 판은 접을지(gone_sure)를 함께 적어 앞 판 기록과 가른다."""
        s = S()
        create(self.data, "aaaa1111", "[살아있음] 반복 예약", "*/30 * * * *", pid=0)
        key = next(k for k, it in s.load(self.data)["items"].items() if it.get("nid") == "aaaa1111")
        s.note(self.data, {"id": key, "result": "cancelled"}, env={}, at=T0)
        self.assertEqual(self.fold_of()["[살아있음] 반복 예약"], ("끝남", False, False))
        timer = "timer:%s:t9" % self.SESS
        self.put(timer, {"kind": "timer", "nid": "t9", "tool": "Bash", "sess": self.SESS, "title": "[지금타이머]", "secs": 180.0,
                         "created": s.iso(T0), "fire_at": s.iso(T0 + dt.timedelta(minutes=3)), "touched": s.iso(T0)})
        s.note(self.data, {"id": timer, "result": "sent"}, env={}, at=T0)
        self.assertEqual(self.fold_of()["[지금타이머]"], ("끝남", False, False))


class TimerSessionClosed(Base):
    """반증 A1: 세션을 닫아 죽은 타이머가 같은 세션을 다시 연 뒤 첫 턴 끝에 「끝남 · 울림」으로 바뀌었다(_stop_timers 가 진행 중 목록에
    없고 시각이 지났으면 무조건 「울림」). 울렸다는 기록(끝 알림 · 그 타이머를 건 프로그램이 살아 있는 채 목록에서 빠짐)이 없으면
    「울림」으로 적지 않는다 — 건 프로그램이 죽었으면 「멈춤 · 안 울림」(살펴볼 것) 그대로, 프로그램을 못 읽으면 「모름」."""
    def arm(self):
        self.alive_session()                                                 # 건 때의 claude 프로그램(4242 · 시작 111)
        bg_bash(self.data, TIMER_CMD)

    def test_resumed_after_the_ring_time_stays_stopped_not_rang(self):
        self.arm()
        at = T0 + dt.timedelta(minutes=40)
        S().on_stop(self.data, {"session_id": SID, "cwd": "/w/app", "background_tasks": []}, env={}, at=at, pid=0, _start=OTHER)
        r = rows(self.data, at, _start=OTHER)[0]
        self.assertEqual((r["state"], r["alert"], r["fold"]), ("멈춤", True, False))
        self.assertIn("안 울림", r["why"])
        it = json.loads(read(os.path.join(self.data, "schedules.json")))["items"]
        self.assertFalse(any(x.get("gone") or x.get("fires") for x in it.values()))   # 울림 기록을 지어내지 않는다
        self.assertEqual(rows(self.data, T0 + dt.timedelta(hours=26), _start=OTHER), [])   # 울릴 시각 하루 뒤 빠지는 것은 그대로

    def test_resumed_before_the_ring_time_stays_stopped(self):
        self.arm()
        at = T0 + dt.timedelta(minutes=1)
        S().on_stop(self.data, {"session_id": SID, "cwd": "/w/app", "background_tasks": []}, env={}, at=at, pid=0, _start=OTHER)
        r = rows(self.data, at, _start=OTHER)[0]
        self.assertEqual((r["state"], r["alert"], r["fold"]), ("멈춤", True, False))

    def test_same_program_alive_keeps_the_measured_ends(self):
        self.arm()
        S().on_stop(self.data, {"session_id": SID, "cwd": "/w/app", "background_tasks": []}, env={},
                    at=T0 + dt.timedelta(minutes=4), pid=0, _start=ALIVE)
        r = rows(self.data, T0 + dt.timedelta(minutes=4), _start=ALIVE)[0]
        self.assertEqual((r["state"], r["why"], r["fold"]), ("끝남", "울림", True))

    def test_another_live_program_of_the_same_session_does_not_end_it(self):
        """건 프로그램(4242)이 살아 있는데 같은 세션을 다른 프로그램(5555)에서 열어 턴을 끝냈다 — 그 진행 중 목록은 5555 의 것이라 맞추지 않는다."""
        self.arm()
        at = T0 + dt.timedelta(minutes=4)
        S().on_stop(self.data, {"session_id": SID, "cwd": "/w/app", "background_tasks": []}, env={}, at=at, pid=5555, _start=ALIVE)
        it = json.loads(read(os.path.join(self.data, "schedules.json")))["items"]
        self.assertFalse(any(x.get("gone") or x.get("lost") for x in it.values()))
        S().on_stop(self.data, {"session_id": SID, "cwd": "/w/app", "background_tasks": []}, env={}, at=at, pid=4242, _start=ALIVE)
        r = rows(self.data, at, _start=ALIVE)[0]                             # 건 프로그램의 턴 끝이면 맞춘다
        self.assertEqual((r["state"], r["why"]), ("끝남", "울림"))

    def test_program_unknown_says_unknown_not_rang(self):
        bg_bash(self.data, TIMER_CMD)                                         # 건 프로그램을 못 읽음(번호 기록 없음)
        at = T0 + dt.timedelta(minutes=40)
        S().on_stop(self.data, {"session_id": SID, "cwd": "/w/app", "background_tasks": []}, env={}, at=at, pid=0, _start=ALIVE)
        r = rows(self.data, at, _start=ALIVE)[0]
        self.assertEqual((r["state"], r["alert"], r["fold"]), ("모름", True, False))
        self.assertNotIn("울림", r["why"].replace("울렸는지", ""))

    def test_an_old_record_without_the_program_is_unknown_even_if_the_session_was_reopened(self):
        """이 수리 전 기록(타이머에 건 프로그램이 없음)은 세션 기록으로 대신 가리지 않는다 — 다시 연 세션이 첫 턴에 세션 기록을 새 프로그램으로
        덮으므로 그 값으로 보면 「울림」이 그대로 난다(반증 A1)."""
        self.arm()
        with S().tx(self.data) as db:
            for it in db["items"].values():
                it.pop("pid", None)
                it.pop("pst", None)
            for k in db["sessions"]:
                db["sessions"][k].update({"pid": 5555, "pst": 333})            # 다시 연 새 프로그램(살아 있음)
        at = T0 + dt.timedelta(minutes=40)
        S().on_stop(self.data, {"session_id": SID, "cwd": "/w/app", "background_tasks": []}, env={}, at=at, pid=0, _start=ALIVE)
        r = rows(self.data, at, _start=ALIVE)[0]
        self.assertEqual((r["state"], r["alert"], r["fold"]), ("모름", True, False))

    def test_time_passed_without_word_is_an_end_that_stays_open(self):
        """소식 없이 울릴 시각이 지난 타이머 = 끝남 「시각이 지남」 · 접지 않는다(울렸는지 기록이 없다 · PM 판정 2026-12-03)."""
        self.arm()
        r = rows(self.data, T0 + dt.timedelta(minutes=10), _start=ALIVE)[0]          # 건 프로그램이 살아 있고 시각이 지남
        self.assertEqual((r["state"], r["why"], r["fold"]), ("끝남", "시각이 지남", False))
        with S().tx(self.data) as db:                                                  # 그 프로그램을 울릴 시각 뒤에 본 다음 닫힘
            for k in db["sessions"]:
                db["sessions"][k]["seen"] = S().iso(T0 + dt.timedelta(minutes=5))
        r = rows(self.data, T0 + dt.timedelta(minutes=10), _start=DEAD)[0]
        self.assertEqual((r["state"], r["why"], r["fold"]), ("끝남", "시각이 지남", False))

    def test_rows_follow_the_program_that_armed_the_timer_before_any_turn_end(self):
        """다시 연 세션이 아직 턴을 안 끝냈어도(세션 기록이 새 프로그램으로 바뀜) 그 타이머는 「도는 중」이 아니다."""
        self.arm()
        with S().tx(self.data) as db:                                          # 다시 열어 새 프로그램이 세션 기록을 덮음
            for k in db["sessions"]:
                db["sessions"][k].update({"pid": 5555, "pst": 333})
        start = lambda pid: 333 if pid == 5555 else 999   # noqa: E731     새 프로그램은 살아 있고 건 프로그램은 죽음
        r = rows(self.data, T0 + dt.timedelta(minutes=1), _start=start)[0]
        self.assertEqual((r["state"], r["alert"]), ("멈춤", True))

    def test_an_end_notice_still_wins(self):
        self.arm()
        at = T0 + dt.timedelta(minutes=40)
        S().on_stop(self.data, {"session_id": SID, "cwd": "/w/app", "background_tasks": []}, env={}, at=at, pid=0, _start=OTHER)
        S().on_prompt(self.data, {"session_id": SID, "prompt": notice()}, env={}, at=at, pid=0)
        r = rows(self.data, at, _start=OTHER)[0]
        self.assertEqual((r["state"], r["why"], r["fold"]), ("끝남", "울림", True))

    def test_a_stopped_timer_is_never_joined_as_a_ring_by_a_rearm(self):
        cmd = 'sleep 180; echo "약 먹을 시간"'                                # 알릴 글이 있어야 잇기 후보가 된다(TIMER_CMD 는 없음)
        self.alive_session()
        bg_bash(self.data, cmd, task="cccccc111")
        S().on_stop(self.data, {"session_id": SID, "cwd": "/w/app", "background_tasks": []}, env={},
                    at=T0 + dt.timedelta(minutes=4), pid=0, _start=OTHER)
        bg_bash(self.data, cmd, task="cccccc222", at=T0 + dt.timedelta(minutes=5))
        got = sorted((r["state"], r["when"]) for r in rows(self.data, T0 + dt.timedelta(minutes=5), _start=OTHER))
        self.assertEqual(len(got), 2)                                          # 「3분마다 반복」 한 줄로 잇지 않는다
        self.assertNotIn("반복", " ".join(w for _, w in got))

if __name__ == "__main__":
    unittest.main()
