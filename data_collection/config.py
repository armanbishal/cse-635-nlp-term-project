DELAY_BETWEEN_REQUESTS = 1.5

REQUEST_TIMEOUT = 15

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}

OUTPUT_BASE_DIR = "output"

MAX_GENERAL_PAGES = 500

CSE_DOMAIN_PREFIX = "https://engineering.buffalo.edu/computer-science-engineering"

FACULTY_DIRECTORY_URLS = [
    "https://engineering.buffalo.edu/computer-science-engineering/people/faculty-directory.html",
]

GENERAL_PAGE_SEEDS = [
    "https://engineering.buffalo.edu/computer-science-engineering.html",
    "https://engineering.buffalo.edu/computer-science-engineering/sitemap.html",
    "https://engineering.buffalo.edu/computer-science-engineering/about-us.html",
    "https://engineering.buffalo.edu/computer-science-engineering/about-us/contact-us.html",
    "https://engineering.buffalo.edu/computer-science-engineering/about-us/our-mission.html",
    "https://engineering.buffalo.edu/computer-science-engineering/about-us/our-values.html",
    "https://engineering.buffalo.edu/computer-science-engineering/about-us/why-choose-cse.html",
    "https://engineering.buffalo.edu/computer-science-engineering/about-us/history.html",
    "https://engineering.buffalo.edu/computer-science-engineering/undergraduate.html",
    "https://engineering.buffalo.edu/computer-science-engineering/undergraduate/admissions.html",
    "https://engineering.buffalo.edu/computer-science-engineering/undergraduate/advisement.html",
    "https://engineering.buffalo.edu/computer-science-engineering/undergraduate/degrees-and-programs.html",
    "https://engineering.buffalo.edu/computer-science-engineering/undergraduate/scholarships.html",
    "https://engineering.buffalo.edu/computer-science-engineering/undergraduate/resources.html",
    "https://engineering.buffalo.edu/computer-science-engineering/undergraduate/experiential-learning.html",
    "https://engineering.buffalo.edu/computer-science-engineering/graduate.html",
    "https://engineering.buffalo.edu/computer-science-engineering/graduate/admissions.html",
    "https://engineering.buffalo.edu/computer-science-engineering/graduate/admissions/application-materials.html",
    "https://engineering.buffalo.edu/computer-science-engineering/graduate/admissions/faq.html",
    "https://engineering.buffalo.edu/computer-science-engineering/graduate/advisement.html",
    "https://engineering.buffalo.edu/computer-science-engineering/graduate/degrees-and-programs.html",
    "https://engineering.buffalo.edu/computer-science-engineering/graduate/degrees-and-programs/ms-in-computer-science-and-engineering.html",
    "https://engineering.buffalo.edu/computer-science-engineering/graduate/degrees-and-programs/phd-in-computer-science-and-engineering.html",
    "https://engineering.buffalo.edu/computer-science-engineering/graduate/degrees-and-programs/ms-program-specializations.html",
    "https://engineering.buffalo.edu/computer-science-engineering/graduate/degrees-and-programs/ms-program-tracks.html",
    "https://engineering.buffalo.edu/computer-science-engineering/graduate/degrees-and-programs/advanced-certificate-in-cybersecurity.html",
    "https://engineering.buffalo.edu/computer-science-engineering/graduate/scholarships-and-awards.html",
    "https://engineering.buffalo.edu/computer-science-engineering/graduate/scholarships-and-awards/assistantship-information.html",
    "https://engineering.buffalo.edu/computer-science-engineering/graduate/resources.html",
    "https://engineering.buffalo.edu/computer-science-engineering/people.html",
    "https://engineering.buffalo.edu/computer-science-engineering/people/staff.html",
    "https://engineering.buffalo.edu/computer-science-engineering/people/phd-roster.html",
    "https://engineering.buffalo.edu/computer-science-engineering/news-and-events.html",
    "https://engineering.buffalo.edu/computer-science-engineering/news-and-events/news.html",
    "https://engineering.buffalo.edu/computer-science-engineering/news-and-events/events.html",
    "https://engineering.buffalo.edu/computer-science-engineering/news-and-events/employment.html",
    "https://engineering.buffalo.edu/computer-science-engineering/alumni-and-friends.html",
]

COURSE_PAGE_URLS = [
    "https://engineering.buffalo.edu/computer-science-engineering/undergraduate/courses.html",
    "https://engineering.buffalo.edu/computer-science-engineering/undergraduate/courses/catalog.html",
    "https://engineering.buffalo.edu/computer-science-engineering/undergraduate/courses/schedule.html",
    "https://engineering.buffalo.edu/computer-science-engineering/undergraduate/courses/special-topics.html",
    "https://engineering.buffalo.edu/computer-science-engineering/undergraduate/courses/enrollments.html",
    "https://engineering.buffalo.edu/computer-science-engineering/graduate/courses.html",
    "https://engineering.buffalo.edu/computer-science-engineering/graduate/courses/catalog.html",
    "https://engineering.buffalo.edu/computer-science-engineering/graduate/courses/schedule.html",
    "https://engineering.buffalo.edu/computer-science-engineering/graduate/courses/course-descriptions.html",
    "https://engineering.buffalo.edu/computer-science-engineering/graduate/courses/special-topics.html",
    "https://engineering.buffalo.edu/computer-science-engineering/graduate/courses/enrollments.html",
    "https://engineering.buffalo.edu/computer-science-engineering/graduate/courses/course-work.html",
    "https://engineering.buffalo.edu/computer-science-engineering/undergraduate/degrees-and-programs/bs-in-computer-science.html",
    "https://engineering.buffalo.edu/computer-science-engineering/undergraduate/degrees-and-programs/bs-in-computer-engineering.html",
    "https://engineering.buffalo.edu/computer-science-engineering/undergraduate/degrees-and-programs/ba-in-computer-science.html",
    "https://engineering.buffalo.edu/computer-science-engineering/undergraduate/degrees-and-programs/bs-ms-in-computer-science-and-engineering.html",
    "https://engineering.buffalo.edu/computer-science-engineering/undergraduate/degrees-and-programs/minor-in-computer-science.html",
    "https://engineering.buffalo.edu/computer-science-engineering/undergraduate/degrees-and-programs/minor-in-cybersecurity.html",
    "https://engineering.buffalo.edu/computer-science-engineering/graduate/degrees-and-programs/ms-in-computer-science-and-engineering.html",
    "https://engineering.buffalo.edu/computer-science-engineering/graduate/degrees-and-programs/phd-in-computer-science-and-engineering.html",
]

RESEARCH_PAGE_URLS = [
    "https://engineering.buffalo.edu/computer-science-engineering/research.html",
    "https://engineering.buffalo.edu/computer-science-engineering/research/research-areas.html",
    "https://engineering.buffalo.edu/computer-science-engineering/research/research-areas/artificial-intelligence.html",
    "https://engineering.buffalo.edu/computer-science-engineering/research/research-areas/artificial-intelligence/artificial-intelligence-and-machine-learning-and-data-mining.html",
    "https://engineering.buffalo.edu/computer-science-engineering/research/research-areas/artificial-intelligence/computer-vision.html",
    "https://engineering.buffalo.edu/computer-science-engineering/research/research-areas/artificial-intelligence/databases-and-data-science.html",
    "https://engineering.buffalo.edu/computer-science-engineering/research/research-areas/artificial-intelligence/information-integrity.html",
    "https://engineering.buffalo.edu/computer-science-engineering/research/research-areas/artificial-intelligence/natural-language-processing.html",
    "https://engineering.buffalo.edu/computer-science-engineering/research/research-areas/systems.html",
    "https://engineering.buffalo.edu/computer-science-engineering/research/research-areas/theory.html",
    "https://engineering.buffalo.edu/computer-science-engineering/research/research-areas/interdisciplinary.html",
    "https://engineering.buffalo.edu/computer-science-engineering/research/centers-and-labs.html",
    "https://engineering.buffalo.edu/computer-science-engineering/research/technical-reports.html",
    "https://engineering.buffalo.edu/computer-science-engineering/research/research-highlights.html",
]


SKIP_URL_PATTERNS = [
    ".host.html",
    "?par_newslist_start=",
    "/config/",
    "jcr:content",
]

SKIP_EXTENSIONS = [
    ".pdf", ".jpg", ".jpeg", ".png", ".gif", ".svg",
    ".mp4", ".mp3", ".zip", ".doc", ".docx", ".pptx",
    ".xlsx", ".css", ".js", ".ico", ".woff", ".woff2",
    ".ttf", ".eot",
]