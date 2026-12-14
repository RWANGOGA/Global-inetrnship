"""Starter career guides, added once when the career_paths table is empty.

General guidance written for Ugandan university students; the placement
office edits, hides or replaces any of them from the dashboard. Skill names
match the platform's skill list so they link to placements and learning.
"""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.orm import Session

from app.infrastructure.orm import CareerPathORM

STARTER_PATHS: list[dict] = [
    {
        "title": "Software developer",
        "summary": "Build and maintain the apps and systems businesses and government run on — web, mobile and back-end services.",
        "courses": ["Computer Science", "Software Engineering", "Information Technology"],
        "skills": ["Python", "JavaScript", "Git", "SQL", "APIs", "React"],
        "roles": ["Junior software developer", "Back-end developer", "Front-end developer", "Mobile developer"],
        "sectors": ["Technology", "Finance and banking", "Telecoms", "Government"],
        "steps": [
            "Years 1–2: get comfortable with one language (Python or JavaScript) and use Git for all your coursework.",
            "Year 2–3: build two or three small projects people can try, and put them on GitHub.",
            "Internship: aim for a software or IT placement where you ship real features with a team.",
            "Final year: learn a framework (React, Django or FastAPI) and databases properly; tidy your portfolio.",
            "After graduating: apply for junior developer roles and keep contributing to open-source or freelance gigs.",
        ],
    },
    {
        "title": "Data analyst",
        "summary": "Turn raw numbers into answers: clean data, build dashboards and explain what they mean to decision makers.",
        "courses": ["Statistics", "Economics", "Computer Science", "Information Technology"],
        "skills": ["SQL", "Excel", "Data Cleaning", "Dashboards", "Statistics", "Python"],
        "roles": ["Data analyst", "Business intelligence analyst", "Research assistant", "Data officer"],
        "sectors": ["Government", "NGO / development", "Finance and banking", "Telecoms", "Health"],
        "steps": [
            "Years 1–2: master Excel and basic statistics; practise on public datasets (UBOS, World Bank).",
            "Year 2–3: learn SQL and one dashboard tool; publish two analyses with clear write-ups.",
            "Internship: look for data or M&E placements with ministries, NGOs or banks.",
            "Final year: add Python for data cleaning and automate one report end to end.",
            "After graduating: apply for analyst roles; show your dashboards in interviews.",
        ],
    },
    {
        "title": "UX and product designer",
        "summary": "Design how apps and services look and work, starting from what real users need.",
        "courses": ["Design", "Computer Science", "Information Technology"],
        "skills": ["Figma", "UI Design", "Prototyping", "UX Research", "Design Systems"],
        "roles": ["Junior UI/UX designer", "Product designer", "UX researcher"],
        "sectors": ["Technology", "Finance and banking", "Media and creative"],
        "steps": [
            "Years 1–2: learn Figma and the basics of layout, type and colour.",
            "Year 2–3: redesign two local apps or services and document why you made each change.",
            "Internship: join a product team where you test designs with real users.",
            "Final year: build a portfolio of 3–4 case studies showing research, sketches and results.",
            "After graduating: apply for junior designer roles; freelance gigs help build the portfolio.",
        ],
    },
    {
        "title": "Brand and graphic designer",
        "summary": "Create the visual identity, campaigns and content that organisations use to stand out.",
        "courses": ["Design", "Mass Communication"],
        "skills": ["Brand Identity", "Typography", "Illustrator", "Copywriting"],
        "roles": ["Graphic designer", "Brand designer", "Creative assistant"],
        "sectors": ["Media and creative", "Telecoms", "NGO / development"],
        "steps": [
            "Years 1–2: learn Illustrator and typography; copy great work to understand it.",
            "Year 2–3: design identities for real small businesses or student groups.",
            "Internship: an agency or in-house brand team shows you how briefs and deadlines work.",
            "Final year: curate a portfolio of your best 6–8 pieces with the brief for each.",
            "After graduating: apply to agencies and in-house teams; take freelance gigs on the side.",
        ],
    },
    {
        "title": "Monitoring and evaluation officer",
        "summary": "Measure whether programmes are working — design indicators, collect data and report results.",
        "courses": ["Economics", "Statistics", "Public Health", "Social Sciences"],
        "skills": ["Monitoring & Evaluation", "Data Analysis", "Report Writing", "Statistics", "Stakeholder Engagement"],
        "roles": ["M&E assistant", "M&E officer", "Programme officer"],
        "sectors": ["NGO / development", "Government", "Health"],
        "steps": [
            "Years 1–2: learn research methods and get confident with Excel and statistics.",
            "Year 2–3: join a research or field data-collection project, even as a volunteer.",
            "Internship: NGO and ministry M&E units take interns for surveys and reporting.",
            "Final year: practise writing short, clear reports and learn one survey tool (KoBo or ODK).",
            "After graduating: apply for M&E assistant roles; short M&E certificates strengthen your CV.",
        ],
    },
    {
        "title": "Policy and research analyst",
        "summary": "Research issues, compare options and write briefs that help leaders make decisions.",
        "courses": ["Law", "Economics", "Mass Communication", "Social Sciences"],
        "skills": ["Policy Analysis", "Research", "Report Writing"],
        "roles": ["Research assistant", "Policy analyst", "Legal researcher"],
        "sectors": ["Government", "NGO / development", "Education"],
        "steps": [
            "Years 1–2: read policy briefs from think tanks and practise summarising them in one page.",
            "Year 2–3: write for a student journal or blog on a topic you care about.",
            "Internship: ministries, parliament research offices and think tanks take research interns.",
            "Final year: make your dissertation policy-relevant and turn it into a short brief.",
            "After graduating: apply for research assistant roles and keep publishing short pieces.",
        ],
    },
    {
        "title": "Health informatics officer",
        "summary": "Keep health records and data systems accurate and useful for clinics and health programmes.",
        "courses": ["Public Health", "Information Technology", "Statistics"],
        "skills": ["Health Informatics", "Patient Records", "Data Cleaning", "Data Analysis"],
        "roles": ["Health records officer", "Health data officer", "HMIS assistant"],
        "sectors": ["Health", "NGO / development", "Government"],
        "steps": [
            "Years 1–2: learn how health facilities record data and the basics of data quality.",
            "Year 2–3: learn DHIS2 basics and data cleaning in Excel.",
            "Internship: hospitals, clinic networks and health NGOs need data interns.",
            "Final year: do a project improving a real data process at a facility.",
            "After graduating: apply for health records and HMIS roles.",
        ],
    },
    {
        "title": "IT support and networks",
        "summary": "Keep an organisation's computers, networks and systems running and secure.",
        "courses": ["Information Technology", "Computer Science", "Engineering"],
        "skills": ["Networking", "Linux", "Troubleshooting", "Cybersecurity"],
        "roles": ["IT support officer", "Network technician", "Systems administrator"],
        "sectors": ["Technology", "Telecoms", "Government", "Education"],
        "steps": [
            "Years 1–2: learn how networks work and get comfortable on the Linux command line.",
            "Year 2–3: set up and secure a small network or server yourself.",
            "Internship: IT departments in banks, telecoms and universities take support interns.",
            "Final year: study for an entry-level certificate (for example CCNA or CompTIA).",
            "After graduating: apply for IT support roles and grow towards networks or security.",
        ],
    },
    {
        "title": "Communications and media officer",
        "summary": "Tell an organisation's story through writing, social media, video and press work.",
        "courses": ["Mass Communication", "Design"],
        "skills": ["Copywriting", "Content Writing", "Social Media", "Photography"],
        "roles": ["Communications assistant", "Social media officer", "Content writer"],
        "sectors": ["Media and creative", "NGO / development", "Telecoms", "Government"],
        "steps": [
            "Years 1–2: write every week — a blog, student paper or radio script.",
            "Year 2–3: run social media for a club or small business and track what works.",
            "Internship: newsrooms, agencies and NGO comms teams take interns.",
            "Final year: build a portfolio of published pieces, campaigns and results.",
            "After graduating: apply for communications roles; freelance writing builds your name.",
        ],
    },
    {
        "title": "Business and finance analyst",
        "summary": "Analyse numbers behind a business — costs, sales, budgets — and recommend what to do next.",
        "courses": ["Business", "Economics", "Statistics"],
        "skills": ["Excel", "Financial Analysis", "Data Analysis", "Report Writing"],
        "roles": ["Business analyst", "Finance assistant", "Credit analyst"],
        "sectors": ["Finance and banking", "Telecoms", "Manufacturing", "Agriculture"],
        "steps": [
            "Years 1–2: get very good at Excel and understand financial statements.",
            "Year 2–3: analyse a real company's accounts and present what you find.",
            "Internship: banks, SACCOs and large companies take finance interns.",
            "Final year: start a professional qualification (for example ACCA or CPA) if finance is your aim.",
            "After graduating: apply for analyst and finance assistant roles.",
        ],
    },
]


def seed_career_paths_if_empty(session: Session) -> int:
    if session.query(CareerPathORM).count():
        return 0
    now = datetime.now(timezone.utc).isoformat()
    for i, p in enumerate(STARTER_PATHS):
        session.add(CareerPathORM(id=uuid4().hex, sort_order=i, created_at=now, updated_at=now, **p))
    session.commit()
    return len(STARTER_PATHS)
