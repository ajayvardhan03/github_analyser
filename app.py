"""
Flask backend for the GitHub Code Analysis Chrome Extension.

Receives a GitHub repository URL from the extension's popup, scrapes
and summarizes its code via an LLM (see analyze.py / LLM/), and
returns an HTML fragment that the extension injects into
frontend/summary.html.
"""

from flask import Flask, request, render_template_string
from flask_cors import cross_origin

from analyze import AnalyzeRepo

app = Flask(__name__)


@app.route("/", methods=["GET","POST"])
@cross_origin()  # Avoid CORS errors
def process():
    """
    GET: returns a plain-text placeholder message (used when the
    endpoint is opened directly in a browser rather than called by
    the extension).

    POST: expects a JSON body of the form
        {"openaiKey": "<OpenAI API key>", "currentPageLink": "<GitHub repo URL>"}
    as sent by frontend/retreive.js. Runs AnalyzeRepo against the
    given repository and returns the resulting HTML summary as the
    response body, or the exception message as plain text if
    anything failed (e.g. invalid key, rate limits, bad repo URL).
    """

    if request.method == "GET":
        return "Open Github Repository and Check the Extension"
    data = request.get_json()
    openai_key = data.get("openaiKey")
    currentPageLink = data.get("currentPageLink")

    try:
        # Call AnalyzeRepo and get detailed summary
        summary_generator = AnalyzeRepo(openai_key, currentPageLink)
        result = summary_generator.run()
        return render_template_string(result)
    except Exception as e:
        return str(e)


if __name__ == "__main__":
    app.run(debug=True, host="localhost", port=8000)
