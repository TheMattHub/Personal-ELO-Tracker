"""Logging games, debts, challenges, tournaments and groups through the forms."""

from datetime import datetime

from tests.test_foundations import ClubTestCase

TODAY = datetime.now().strftime("%Y-%m-%d")


class FormTests(ClubTestCase):
    def setUp(self):
        super().setUp()
        self.owner, _ = self.register("Olga")
        self.create_group(self.owner)
        self.ben = self.join("Ben")
        self.cleo = self.join("Cleo")
        self.ids = {name: str(self.user_id(name)) for name in ("Olga", "Ben", "Cleo")}

    def log(self, client, white="Olga", black="Ben", result="white", **extra):
        data = {"game_type": "standard", "white_user_id": self.ids.get(white, ""), "black_user_id": self.ids.get(black, ""),
                "result": result, "played_at": TODAY, **extra}
        return client.post("/groups/club/matches", data=data, follow_redirects=True)

    def page(self, path, client=None):
        return (client or self.owner).get(f"/groups/club/{path}").data.decode()

    def test_saving_shows_the_rating_change_and_offers_a_rematch(self):
        page = self.log(self.owner).data.decode()
        self.assertIn("Match saved.", page)
        self.assertIn("+12", page)
        self.assertIn("Ben would like a recount.", page)
        rematch = self.page("matches?rematch=1")
        black = rematch.split('name="black_user_id"')[1].split("</select>")[0]
        self.assertIn(f'<option value="{self.ids["Olga"]}" selected>', black)

    def test_opponents_are_ordered_and_coloured_by_the_last_game(self):
        self.log(self.owner, black="Cleo")
        page = self.page("matches")
        self.assertLess(page.index('data-name="Cleo"'), page.index('data-name="Ben"'))
        self.assertIn('data-next-colour="black"', page)
        with_opponent = self.page(f"matches?opponent={self.ids['Cleo']}")
        white = with_opponent.split('name="white_user_id"')[1].split("</select>")[0]
        self.assertIn(f'<option value="{self.ids["Cleo"]}" selected>', white)

    def test_a_refused_game_keeps_what_was_typed(self):
        page = self.log(self.owner, result="", notes="Rain stopped play", opening_name="Bongcloud").data.decode()
        self.assertIn("Invalid result.", page)
        self.assertIn("Rain stopped play", page)
        self.assertIn('value="Bongcloud"', page)
        self.assertEqual(self.query("SELECT COUNT(*) AS total FROM matches")[0]["total"], 0)

    def test_guest_gets_the_name_that_was_typed(self):
        self.log(self.owner, black="", black_use_guest="1", black_guest_name="Uncle Bob", black_guest_email="bob@example.com")
        self.assertEqual(self.query("SELECT name FROM users WHERE is_placeholder = 1")[0]["name"], "Uncle Bob")

    def test_opponent_confirms_from_the_log_page(self):
        self.log(self.ben)
        self.assertNotIn("Did this happen?", self.page("matches", self.ben))
        self.assertNotIn("Did this happen?", self.page("matches", self.cleo))
        self.assertIn("Did this happen?", self.page("matches"))
        answer = self.owner.post("/groups/club/confirmations", data={"match_id": "1", "next_url": "/groups/club/matches"})
        self.assertEqual(answer.location, "/groups/club/matches")
        outside = self.owner.post("/groups/club/confirmations", data={"match_id": "1", "next_url": "//evil.example"})
        self.assertEqual(outside.location, "/groups/club/confirmations")

    def test_only_the_reporter_and_admins_see_the_edit_link(self):
        self.log(self.ben)
        link = "/groups/club/matches/1/edit"
        self.assertIn(link, self.page("matches", self.ben))
        self.assertIn(link, self.page("matches"))
        self.assertNotIn(link, self.page("matches", self.cleo))

    def test_history_opens_in_pages(self):
        for _ in range(26):
            self.log(self.owner)
        first = self.page("matches")
        self.assertEqual(first.count('class="match-row"'), 25)
        self.assertIn("Show older games", first)
        self.assertEqual(self.page("matches?show=125").count('class="match-row"'), 26)

    def test_editing_a_note_does_not_reopen_a_paid_coffee(self):
        self.log(self.owner)
        self.ben.post("/groups/club/coffee", data={"action": "settle", "ledger_id": "1"})
        edit = {"game_type": "standard", "white_user_id": self.ids["Olga"], "black_user_id": self.ids["Ben"],
                "result": "white", "played_at": TODAY, "notes": "Good game"}
        self.owner.post("/groups/club/matches/1/edit", data=edit)
        self.assertEqual([row["is_settled"] for row in self.query("SELECT * FROM coffee_ledger")], [1])
        self.owner.post("/groups/club/matches/1/edit", data={**edit, "result": "black"})
        debt = self.query("SELECT * FROM coffee_ledger")
        self.assertEqual([(str(row["debtor_user_id"]), row["is_settled"]) for row in debt], [(self.ids["Olga"], 0)])

    def test_a_pair_settles_in_one_go_but_not_other_peoples_debts(self):
        self.log(self.owner)
        self.log(self.owner)
        self.log(self.owner, white="Olga", black="Cleo")
        self.ben.post("/groups/club/coffee", data={"action": "settle", "ledger_id": ["1", "2", "3"]})
        self.assertEqual(self.query("SELECT SUM(is_settled) AS total FROM coffee_ledger")[0]["total"], 0)
        self.ben.post("/groups/club/coffee", data={"action": "settle", "ledger_id": ["1", "2"]})
        self.assertEqual([row["is_settled"] for row in self.query("SELECT * FROM coffee_ledger ORDER BY id")], [1, 1, 0])

    def test_a_game_only_completes_a_challenge_between_its_players(self):
        self.ben.post("/groups/club/challenges", data={"action": "create", "challenged_user_id": self.ids["Cleo"]})
        self.log(self.owner, challenge_id="1")
        self.assertEqual(self.query("SELECT status FROM challenges")[0]["status"], "open")
        self.log(self.owner, white="Ben", black="Cleo")
        self.assertEqual(self.query("SELECT status FROM challenges")[0]["status"], "completed")

    def test_calling_off_a_challenge(self):
        def call_off(client):
            client.post("/groups/club/challenges", data={"action": "call_off", "challenge_id": "1"})
            return self.query("SELECT status FROM challenges WHERE id = 1")[0]["status"]

        self.ben.post("/groups/club/challenges", data={"action": "create", "challenged_user_id": self.ids["Cleo"]})
        self.assertEqual(call_off(self.owner), "open")
        self.assertEqual(call_off(self.cleo), "open")
        self.cleo.post("/groups/club/challenges", data={"action": "accept", "challenge_id": "1"})
        self.assertEqual(call_off(self.cleo), "declined")

    def test_tournament_result_needs_one_tap(self):
        self.owner.post("/groups/club/tournaments",
                        data={"action": "create", "name": "Cup", "format": "round_robin", "participant_ids": list(self.ids.values())})
        page = self.page("tournaments")
        self.assertIn("Games left: 3", page)
        self.assertNotIn("Crown the winner", page)
        for game in self.query("SELECT id FROM tournament_games"):
            answer = self.owner.post("/groups/club/tournaments",
                                     data={"action": "record", "tournament_id": "1", "game_id": game["id"], "result": "white"})
            self.assertTrue(answer.location.endswith("#cup-1"))
        self.assertEqual({row["played_at"] for row in self.query("SELECT played_at FROM tournament_games")}, {TODAY})
        self.assertIn("Crown the winner", self.page("tournaments"))
        self.assertNotIn("Crown the winner", self.page("tournaments", self.ben))

    def rated_cup(self, **extra):
        self.owner.post("/groups/club/tournaments", data={"action": "create", "name": "Cup", "format": "round_robin",
                                                          "participant_ids": [self.ids["Olga"], self.ids["Ben"]], **extra})

    def record(self, client, result):
        client.post("/groups/club/tournaments", data={"action": "record", "tournament_id": "1", "game_id": "1", "result": result})
        return self.query("SELECT * FROM matches")

    def test_unrated_cup_leaves_the_ladder_alone(self):
        self.rated_cup()
        self.assertEqual(self.record(self.owner, "white"), [])

    def test_rated_cup_feeds_ratings_and_coffee_once(self):
        self.rated_cup(is_rated="1")
        self.record(self.owner, "white")
        matches = self.record(self.owner, "black")
        self.assertEqual([(row["result"], row["confirmation_status"]) for row in matches], [("black", "confirmed")])
        deltas = {row["user_id"]: row["delta"] for row in self.query("SELECT * FROM rating_history")}
        self.assertEqual(deltas, {matches[0]["black_user_id"]: 12.0, matches[0]["white_user_id"]: -12.0})
        debts = self.query("SELECT * FROM coffee_ledger")
        self.assertEqual([row["debtor_user_id"] for row in debts], [matches[0]["white_user_id"]])
        self.assertIn("Cup", self.page("matches").split('id="history"')[1])

    def test_players_result_in_a_rated_cup_waits_for_the_opponent(self):
        self.rated_cup(is_rated="1")
        self.assertEqual(self.record(self.ben, "white")[0]["confirmation_status"], "pending")
        self.assertEqual(self.query("SELECT * FROM rating_history"), [])
        self.owner.post("/groups/club/confirmations", data={"match_id": "1"})
        self.assertEqual(len(self.query("SELECT * FROM rating_history")), 2)

    def test_nobody_can_flip_a_cup_result_and_confirm_it_alone(self):
        self.rated_cup(is_rated="1")
        self.record(self.owner, "white")
        match = self.record(self.ben, "black")[0]
        self.assertEqual(match["confirmation_status"], "pending")
        self.ben.post("/groups/club/confirmations", data={"match_id": match["id"]})
        self.assertEqual(self.query("SELECT * FROM matches")[0]["confirmation_status"], "pending")

    def test_a_cup_result_changes_only_on_the_tournament_page(self):
        self.rated_cup(is_rated="1")
        match = self.record(self.owner, "white")[0]
        edit = {"game_type": "standard", "white_user_id": match["white_user_id"], "black_user_id": match["black_user_id"],
                "result": "white", "played_at": TODAY, "opening_name": "Bongcloud"}
        self.owner.post("/groups/club/matches/1/edit", data={**edit, "result": "black"})
        self.owner.post("/groups/club/matches/1/delete")
        stored = self.query("SELECT * FROM matches")[0]
        self.assertEqual((stored["result"], stored["deleted_at"], stored["opening_name"]), ("white", None, None))
        self.owner.post("/groups/club/matches/1/edit", data=edit)
        self.assertEqual(self.record(self.owner, "draw")[0]["opening_name"], "Bongcloud")

    def test_a_group_needs_only_a_name(self):
        for _ in range(2):
            self.owner.post("/groups/create", data={"name": "Café Élan!"})
        self.owner.post("/groups/create", data={"name": "棋"})
        slugs = {row["slug"] for row in self.query("SELECT slug FROM groups_workspace")}
        self.assertEqual(slugs, {"club", "cafe-elan", "cafe-elan-2", "club-2"})
        refused = self.owner.post("/groups/create", data={"name": "Night Owls", "slug": "club"}).data.decode()
        self.assertIn('value="Night Owls"', refused)
