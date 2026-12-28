"""The public side of event registration: the events list, the public page (photo, About formatting,
organizers), writing to the organizers, and the optional emergency contact."""
import io

from test_registration import club_event, entry, setup, slug_of  # noqa: F401  (fixture)
from test_route_management import row


def jpeg(size=(1600, 600), color=(40, 90, 140)):
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "JPEG")
    return buf.getvalue()


def test_emergency_contact_is_optional(app, client, club_event):
    bob, eid = club_event
    setup(bob, eid)
    slug = slug_of(app, eid)
    form = client().get(f"/e/{slug}/register").get_data(as_text=True)
    assert "(optional)" in form and 'name="emergency" value="" placeholder="Name and phone number">' in form
    r = client().post(f"/e/{slug}/register", entry(emergency=""))
    assert r.status_code == 302
    assert row(app, "SELECT emergency FROM registrations")["emergency"] == ""


def test_events_list_and_search(app, client, club_event):
    bob, eid = club_event
    anyone = client()
    assert "No events are taking registrations" in anyone.get("/events").get_data(as_text=True)
    setup(bob, eid)
    page = anyone.get("/events").get_data(as_text=True)
    assert "Gold Country Classic" in page and f"/e/{slug_of(app, eid)}" in page and "Registration open" in page
    assert "Gold Country RC" in page
    assert "Gold Country Classic" in anyone.get("/events?q=gold+rc").get_data(as_text=True)
    assert "No upcoming events match" in anyone.get("/events?q=sacramento").get_data(as_text=True)
    assert "No upcoming events match" in anyone.get("/events?kind=poker").get_data(as_text=True)
    assert "Gold Country Classic" in anyone.get("/events?kind=tsd").get_data(as_text=True)
    assert 'href="/events"' in anyone.get("/").get_data(as_text=True)             # in the menu
    # the club's page lists it too
    assert "Coming up" in anyone.get("/clubs/gold-country-rc").get_data(as_text=True)
    # a page that isn't up yet (opens later, hidden until then) isn't listed
    setup(bob, eid, opens_date="2029-01-01", show_before="")
    assert "Gold Country Classic" not in anyone.get("/events").get_data(as_text=True)
    setup(bob, eid, opens_date="2029-01-01")
    assert "Opens" in anyone.get("/events").get_data(as_text=True)
    # past events aren't listed
    with app.app_context():
        import db
        db.run("UPDATE events SET event_date = '2001-01-01'")
    assert "Gold Country Classic" not in anyone.get("/events").get_data(as_text=True)


def test_public_page_about_organizers_and_contact(app, client, club_event):
    bob, eid = club_event
    setup(bob, eid, about="Our spring classic.\n\n## What's included\n- Route sheets\n- **Lunch** at the Old Mill\n\n<script>x</script>")
    slug = slug_of(app, eid)
    v = client()
    page = v.get(f"/e/{slug}").get_data(as_text=True)
    assert "<h3>What&#39;s included</h3>" in page or "<h3>What's included</h3>" in page
    assert "<li>Route sheets</li>" in page and "<strong>Lunch</strong>" in page
    assert "<script>x</script>" not in page and "&lt;script&gt;" in page
    assert "Organizers" in page and "Bob." in page and "bob@example.com" not in page
    assert f"/e/{slug}/contact" in page
    r = v.post(f"/e/{slug}/contact", {"name": "Jordan", "email": "nope", "message": "Is there a novice class?"})
    assert b"Give your name" in r.data
    v.post(f"/e/{slug}/contact", {"name": "Jordan Lee", "email": "jordan@example.com", "message": "Is there a novice class?"})
    mail = app.extensions["outbox"][-1]
    assert mail["to"] == "bob@example.com" and mail["reply_to"] == "jordan@example.com"
    assert "Is there a novice class?" in mail["body"]
    # a script filling the hidden field: looks sent, nothing goes
    n = len(app.extensions["outbox"])
    r = v.post(f"/e/{slug}/contact", {"name": "Bot", "email": "b@x.io", "message": "Buy things", "website": "x"})
    assert b"Sent." in r.data and len(app.extensions["outbox"]) == n


def test_event_photo(app, client, club_event):
    bob, eid = club_event
    setup(bob, eid)
    slug = slug_of(app, eid)
    assert "No photo yet" in bob.get(f"/e/{slug}").get_data(as_text=True)          # organizers see the spot
    assert "No photo yet" not in client().get(f"/e/{slug}").get_data(as_text=True)   # visitors don't
    r = bob.post(f"/events/{eid}/registration/photo", {"photo": (io.BytesIO(jpeg()), "p.jpg")}, follow_redirects=True)
    assert b"Tick the box" in r.data
    r = bob.post(f"/events/{eid}/registration/photo", {"photo": (io.BytesIO(jpeg()), "p.jpg"), "rights": "1"},
                 follow_redirects=True)
    assert b"Photo saved." in r.data                                          # said beside the photo
    name = row(app, "SELECT photo FROM event_registration")["photo"]
    assert name
    v = client()
    page = v.get(f"/e/{slug}").get_data(as_text=True)
    assert f"/route-photos/{name}.jpg" in page
    assert v.get(f"/route-photos/{name}.jpg").status_code == 200                  # anyone can see it
    assert f"/route-photos/{name}-sm.jpg" in v.get("/events").get_data(as_text=True)
    bob.post(f"/events/{eid}/registration/photo", {"action": "remove"})
    assert row(app, "SELECT photo FROM event_registration")["photo"] is None
    # a phone's 4032 x 3024 JPEG with a second picture inside
    from test_route_photo import phone_jpeg
    r = bob.post(f"/events/{eid}/registration/photo", {"photo": (io.BytesIO(phone_jpeg()), "IMG_0001.jpg"), "rights": "1"},
                 follow_redirects=True)
    assert b"Photo saved." in r.data and row(app, "SELECT photo FROM event_registration")["photo"]
    # a file that isn't a picture: the reason shows beside the photo
    r = bob.post(f"/events/{eid}/registration/photo", {"photo": (io.BytesIO(b"not a picture"), "x.jpg"), "rights": "1"},
                 follow_redirects=True)
    page = r.get_data(as_text=True)
    assert page.index("isn&#39;t a picture we can read") > page.index('id="photo"')
    assert v.get(f"/route-photos/{name}.jpg").status_code == 404


def test_organizers_are_told_why_visitors_cant_see_the_page(app, client, club_event):
    from conftest import set_stage
    bob, eid = club_event
    set_stage(bob, eid, "draft")
    page = setup(bob, eid, opens_date="2020-01-01", show_before="1").get_data(as_text=True)
    assert "the event is still a draft" in page and "Open the event" in page
    slug = slug_of(app, eid)
    assert client().get(f"/e/{slug}").status_code == 404                        # visitors: not there
    assert "Gold Country Classic" not in client().get("/events").get_data(as_text=True)
    pub = bob.get(f"/e/{slug}").get_data(as_text=True)                          # the organizer sees why
    assert "the event is still a draft" in pub and "Open the event" in pub
    bob.post(f"/events/{eid}/stage", {"action": "forward"})                     # the button
    assert client().get(f"/e/{slug}").status_code == 200
    assert "Gold Country Classic" in client().get("/events").get_data(as_text=True)
    assert "the event is still a draft" not in bob.get(f"/events/{eid}/registration").get_data(as_text=True)
    # hidden until it opens
    page = setup(bob, eid, opens_date="2031-01-01", show_before="").get_data(as_text=True)
    assert "until registration opens" in page


def test_checkin_time_and_timing_badge(app, client, club_event):
    bob, eid = club_event
    with app.app_context():
        import db
        e = db.one("SELECT * FROM events WHERE id = ?", eid)
    r = bob.post(f"/events/{eid}/details", {"title": e["title"], "event_date": "2030-05-04", "start_time": "09:00:00",
                                        "checkin_time": "08:00"})
    assert row(app, "SELECT checkin_time FROM events WHERE id = ?", eid)["checkin_time"] == "08:00"
    setup(bob, eid)
    slug = slug_of(app, eid)
    page = client().get(f"/e/{slug}").get_data(as_text=True)
    assert "Check-in 8:00 am · first car out 9:01 am" in page
    assert "Timed with Richta" in page                                          # a TSD rally not timed by the app
    client().post(f"/e/{slug}/register", entry())
    mail = next(m for m in app.extensions["outbox"] if m["to"] == "jordan@example.com")
    assert "check-in 8:00 am, first car out 9:01 am" in mail["body"]
    with app.app_context():
        import registration
        assert [registration.clock12(t) for t in ("00:15", "12:00", "13:05:00", "", "x")] == [
            "12:15 am", "12:00 pm", "1:05 pm", "", ""]
