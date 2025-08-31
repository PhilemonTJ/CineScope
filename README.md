# CineScope – Movies & TV Shows Explorer

CineScope is a Flask web app for browsing curated movies and TV shows, with a built-in analytics dashboard and local feedback form. It features in-site trailer modal playback and tracks user interactions for analytics.

## Features

- Browse hand-picked movies and TV shows
- Watch trailers in a modal popup
- Analytics dashboard (page views, bounce rate, session stats, top clicks)
- Local feedback form (stored in SQLite)
- Google Analytics (optional, via environment variable)
- All analytics data stored locally in SQLite

## Getting Started

### Prerequisites

- Python 3.8+
- Chrome/Mozilla Firefox Browser

### Installation

1. Clone or download this repository.
2. Install dependencies:
    ```sh
    pip install -r requirements.txt
    ```
3. Run the app:
    ```sh
    python app.py
    ```
4. Open [http://127.0.0.1:3000/](http://127.0.0.1:3000/) in your browser.

### Optional: Google Analytics

To enable Google Analytics, set the `GA_MEASUREMENT_ID` environment variable before running the app:

```sh
export GA_MEASUREMENT_ID=G-XXXXXXXXXX
python app.py
```

## Project Structure

```
CineScope/
├── app.py
├── cinescope.db
├── requirements.txt
│ ├── data/
│ │ ├── movies.json
| | └── tv_shows.json
│ ├── static/
| | └── style.css
│ ├── templates/
│ │ ├── base.html
│ │ ├── home.html
│ │ ├── movies.html
│ │ ├── tv.html
│ │ ├── contact.html
| | └── dashboard.html
└── README.md
```
- `app.py`: Main Flask application
- `cinescope.db`: SQLite database (auto-created)
- `data/`: Static data for movies and TV shows
- `static/`: CSS styles
- `templates/`: Jinja2 HTML templates

## Notes

- The analytics dashboard (`/dashboard`) is restricted to localhost for privacy.
- All feedback and analytics are stored locally in `cinescope.db`.
- No user authentication is implemented.

## License
Part of Web Analytics Project
