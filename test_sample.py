from streamlit.testing.v1 import AppTest


def test_tickets():
    app = AppTest.from_file("ui.py", default_timeout=30).run()
    assert not app.exception
    choices = app.selectbox[0].options
    assert len(choices) == 5
    for ticket in choices:
        app.selectbox[0].select(ticket).run()
        assert not app.exception
        assert len(app.metric) == 3
    app.selectbox[0].select("SLA violation").run()
    assert "Escalate" in app.warning[0].value
    app.number_input[0].set_value(0).run()
    assert not app.warning
    assert "within" in app.info[0].value
