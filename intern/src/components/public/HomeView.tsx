"use client";

import React, { useEffect, useState } from "react";
import { useApp } from "../../context/AppContext";
import { Icon } from "../icons/Icons";
import { PlacementCard } from "./PlacementCard";
import { TestimonialCarousel } from "./TestimonialCarousel";
import { fetchCatalog, isApiEnabled, fetchPublicTestimonials, fetchHomeStats } from "../../lib/api";
import type { Catalog, HomeStatsDto, TestimonialDto } from "../../lib/api";
import type { Placement } from "../../types";
import { fetchPublicPartners, type Partner } from "../../lib/talent";

function getOrganizationCount(stats: HomeStatsDto | null, type: string): number | null {
  if (!stats) return null;
  return Object.entries(stats.org_counts)
    .filter(([name]) => name.toLowerCase().includes(type))
    .reduce((total, [, count]) => total + count, 0);
}

const COUNT_THRESHOLD = 50;

function formatCount(count: number | null): string {
  return count === null ? "—" : count.toLocaleString();
}

export function HomeView() {
  const {
    placements,
    getOrg,
    route,
    go,
    setType,
    openPlacement,
    setTypeFilter,
    setSearchQuery,
  } = useApp();

  const [heroType, setHeroType] = useState("All");
  const [heroQuery, setHeroQuery] = useState("");
  const [heroLoc, setHeroLoc] = useState("Anywhere");
  const [testimonials, setTestimonials] = useState<TestimonialDto[]>([]);
  const [testimonialsLoading, setTestimonialsLoading] = useState(true);
  const [stats, setStats] = useState<HomeStatsDto | null>(null);
  const [partners, setPartners] = useState<Partner[]>(
    isApiEnabled ? [] : [{ id: "mak", name: "Makerere University", kind: "university", sort_order: 0, is_active: true }]
  );

  useEffect(() => {
    if (!isApiEnabled) return;
    let active = true;
    fetchPublicPartners()
      .then((rows) => {
        // Universities first, then organisations, each in the admin's order.
        if (active) setPartners([...rows].sort((a, b) => (a.kind === b.kind ? 0 : a.kind === "university" ? -1 : 1)));
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
    // Re-read whenever Home is shown: the public site stays mounted behind the
    // dashboard, so partners an admin just added would otherwise not appear.
  }, [route]);

  const handleHeroSearch = (e: React.FormEvent) => {
    e.preventDefault();
    setTypeFilter(heroType);
    // The location box used to be ignored; the index search matches it.
    setSearchQuery([heroQuery.trim(), heroLoc === "Anywhere" ? "" : heroLoc].filter(Boolean).join(" "));
    go("placements");
  };

  // Load published listings for the home page's current opportunities section.
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const availablePlacements = catalog?.placements ?? (isApiEnabled ? [] : placements);
  const placementsById = new Map(availablePlacements.map((placement) => [placement.id, placement]));
  const listedFromStats = (stats?.recent_placements ?? [])
    .map((placement) => placementsById.get(placement.id))
    .filter((placement): placement is Placement => Boolean(placement));
  const currentPlacements = listedFromStats.length > 0
    ? listedFromStats
    : availablePlacements.filter((placement) => ["open", "closing"].includes(placement.status.toLowerCase()));
  const latest = [...currentPlacements]
    .sort((a, b) => Date.parse(b.publishedAt || "") - Date.parse(a.publishedAt || ""))
    .slice(0, 6);
  // Real, currently open listings for the dark "Open now" panel (it used to show invented numbers).
  const termRows = latest.slice(0, 4);
  const orgLabel = (p: Placement) => getOrg(p.orgId)?.name || "Organisation";
  const totalPlacements = stats?.total_placements ?? (isApiEnabled
    ? null
    : placements.filter((placement) => ["open", "closing"].includes(placement.status.toLowerCase())).length);
  const companyCount = getOrganizationCount(stats, "company");
  const governmentCount = getOrganizationCount(stats, "government");
  const ngoCount = getOrganizationCount(stats, "ngo");
  const universityCount = getOrganizationCount(stats, "university");
  const organizationTotal = stats?.total_organizations ?? null;
  const studentTotal = stats?.total_students ?? null;
  const applicationTotal = stats?.total_applications ?? null;
  const ngoUniversityCount = ngoCount === null || universityCount === null
    ? null
    : ngoCount + universityCount;

  useEffect(() => {
    if (!isApiEnabled) return;
    let active = true;
    fetchCatalog()
      .then((data) => {
        if (active) setCatalog(data);
      })
      .catch((err) => console.error("Failed to fetch current placements", err));
    return () => {
      active = false;
    };
  }, [isApiEnabled]);

  // Fetch testimonials for carousel
  useEffect(() => {
    if (!isApiEnabled) {
      setTestimonialsLoading(false);
      return;
    }
    let active = true;
    fetchPublicTestimonials(10)
      .then((data) => {
        if (active) setTestimonials(data);
      })
      .catch((err) => console.error("Failed to fetch testimonials", err))
      .finally(() => {
        if (active) setTestimonialsLoading(false);
      });
    return () => {
      active = false;
    };
  }, [isApiEnabled]);

  // Fetch home stats
  useEffect(() => {
    if (!isApiEnabled) return;
    let active = true;
    fetchHomeStats()
      .then((data) => {
        if (active) setStats(data);
      })
      .catch((err) => console.error("Failed to fetch home stats", err));
    return () => {
      active = false;
    };
  }, [isApiEnabled]);

  return (
    <>
      <section className="hero">
        <div className="wrap hero-grid">
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: "10px", marginBottom: "20px" }}>
              <span className="lbl blue">The placement office, in software</span>
            </div>
            <h1>
              BrighterWorks.
            </h1>
            <p className="lede">
              BrighterWorks connects students, graduates seeking jobs, universities, and employers through verified placements,
              skill-based matching, and a transparent application process — from first search to final offer.
            </p>

            <form className="searchcard" onSubmit={handleHeroSearch}>
              <div className="searchgrid">
                <div className="sf">
                  <label className="lbl">Search</label>
                  <input
                    id="hq"
                    placeholder="Role, skill or organisation"
                    value={heroQuery}
                    onChange={(e) => setHeroQuery(e.target.value)}
                  />
                </div>
                <div className="sf">
                  <label className="lbl">Placement type</label>
                  <select
                    id="hType"
                    value={heroType}
                    onChange={(e) => setHeroType(e.target.value)}
                  >
                    <option value="All">All organisations</option>
                    <option value="Company">Companies</option>
                    <option value="Government">Government agencies</option>
                    <option value="NGO">NGOs and foundations</option>
                    <option value="University">University departments</option>
                  </select>
                </div>
                <div className="sf">
                  <label className="lbl">Location</label>
                  <select id="hLoc" value={heroLoc} onChange={(e) => setHeroLoc(e.target.value)}>
                    <option>Anywhere</option>
                    <option>Kampala</option>
                    <option>Nairobi</option>
                    <option>Remote</option>
                  </select>
                </div>
                <button type="submit" aria-label="Search">
                  <Icon name="search" size={16} />
                </button>
              </div>
            <div className="search-meta">
              <span>No account needed to browse.</span>
              <span><b>{formatCount(totalPlacements)}</b> current open placements</span>
              <span>Requirements are stated before anyone applies</span>
            </div>
            </form>
          </div>

          <div>
            <div className="arch-photo hero-photo">
              <img
                src="./img/hero.jpg"
                alt="Students working together on a laptop in a university library"
                loading="eager"
                fetchPriority="high"
                width={900}
                height={900}
              />
              <div className="cap">Makerere University · placement briefing</div>
            </div>
            {/* Community totals appear once they are meaningful; tiny
                numbers ("1 student · 0 applications") undersold the platform. */}
            <div className="counts">
              <div><b>{formatCount(totalPlacements)}</b><span>Open opportunities</span></div>
              <div><b>{formatCount(organizationTotal)}</b><span>Organisations</span></div>
              {(studentTotal ?? 0) >= COUNT_THRESHOLD ? (
                <div><b>{formatCount(studentTotal)}</b><span>Students</span></div>
              ) : (
                <div><b>Auto</b><span>Document checks on upload</span></div>
              )}
              {(applicationTotal ?? 0) >= COUNT_THRESHOLD ? (
                <div><b>{formatCount(applicationTotal)}</b><span>Applications</span></div>
              ) : (
                <div><b>100%</b><span>Requirements published</span></div>
              )}
            </div>
          </div>
        </div>

        <div className="wrap">
          {/* Partners come from the admin dashboard (Partners page): adding or
              removing one never needs a code change. */}
          {partners.length > 0 && (
            <div className="trust" aria-label="Partners">
              <span className="trust-h">Partners —</span>
              {partners.map((p) =>
                p.website ? (
                  <a key={p.id} href={p.website} target="_blank" rel="noopener noreferrer">{p.name}</a>
                ) : (
                  <span key={p.id}>{p.name}</span>
                )
              )}
            </div>
          )}
          <div className="freebar">
            <div>
              <b>Free to browse and apply</b>
              <span>30 applications a month on the free plan.</span>
            </div>
            <div>
              <b>Post free</b>
              <span>3 internships and 3 jobs open at a time, no card.</span>
            </div>
            <div>
              <b>Staff never pay</b>
              <span>Only an organisation&apos;s owner or admins manage billing.</span>
            </div>
          </div>
        </div>
      </section>

      <section className="sec">
        <div className="wrap">
          <div className="sec-h">
            <div>
              <span className="lbl">01 — Who lists with BrighterWorks</span>
              <h2>
                Three kinds of host,<br />
                one <em>stated</em> standard.
              </h2>
            </div>
            <p>
              Every organisation is verified before a placement goes live. Government agencies and NGOs publish the same requirement fields as companies.
            </p>
          </div>
          <div className="orgs">
            <div className="orgcard">
              <div className="shape"></div>
              <span className="num">01</span>
              <h3>Companies</h3>
              <p>Studios, banks and technology firms posting paid internships with named mentors and a defined workstream.</p>
              <a
                href="#placements"
                onClick={(e) => {
                  e.preventDefault();
                  setType("Company");
                }}
              >
                {formatCount(companyCount)} organisations <Icon name="arrow" size={11} />
              </a>
            </div>
            <div className="orgcard">
              <div className="shape"></div>
              <span className="num">02</span>
              <h3>Government agencies</h3>
              <p>Ministries, authorities and city offices running attachment programmes with public-sector supervision.</p>
              <a
                href="#placements"
                onClick={(e) => {
                  e.preventDefault();
                  setType("Government");
                }}
              >
                {formatCount(governmentCount)} organisations <Icon name="arrow" size={11} />
              </a>
            </div>
            <div className="orgcard">
              <div className="shape"></div>
              <span className="num">03</span>
              <h3>NGOs and universities</h3>
              <p>Foundations, research groups and university departments with fieldwork or lab-based placements.</p>
              <a
                href="#placements"
                onClick={(e) => {
                  e.preventDefault();
                  setType("NGO");
                }}
              >
                {formatCount(ngoUniversityCount)} organisations <Icon name="arrow" size={11} />
              </a>
            </div>
          </div>
        </div>
      </section>

      <section className="sec" style={{ paddingTop: 0 }}>
        <div className="wrap placed">
          <div className="photo-frame wide">
            <img
              src="./img/students.jpg"
              alt="Five students sitting together on campus"
              loading="lazy"
              decoding="async"
              width={1024}
              height={576}
            />
          </div>
          <div>
            <span className="lbl">Students &amp; job seekers</span>
            <h2
              className="serif"
              style={{
                fontSize: "clamp(26px,3vw,38px)",
                lineHeight: 1.05,
                margin: "12px 0 14px",
              }}
            >
              See your eligibility before you apply.
            </h2>
            <p
              style={{
                fontSize: "13.5px",
                lineHeight: 1.7,
                color: "var(--ink-2)",
                maxWidth: "420px",
              }}
            >
              Every listing states its courses, minimum grade and documents. Your verified record is checked against them, so you know where you qualify — before you apply, not after a rejection.
            </p>
            <ul className="home-facts">
              <li><Icon name="check" size={13} /> Courses, grade and documents shown on every listing</li>
              <li><Icon name="check" size={13} /> Documents verified once by the placement office</li>
              <li><Icon name="check" size={13} /> Track every application and offer in one place</li>
            </ul>
            <button
              type="button"
              className="btn btn-sm"
              style={{ marginTop: "16px" }}
              onClick={() => go("placements")}
            >
              Browse opportunities <Icon name="arrow" size={12} />
            </button>
          </div>
        </div>
      </section>

      {/* Testimonial Carousel */}
      {/* Shown only once approved testimonials exist (an empty box looked unfinished). */}
      {!testimonialsLoading && testimonials.length > 0 && (
        <TestimonialCarousel testimonials={testimonials} />
      )}

      <section className="sec" style={{ paddingTop: 0 }}>
        <div className="wrap">
          <div className="spec">
            <div>
              <span className="lbl">02 — Requirements</span>
              <h2
                className="serif"
                style={{
                  fontSize: "clamp(28px,3.2vw,44px)",
                  lineHeight: 1.03,
                  margin: "14px 0 16px",
                }}
              >
                The bar is published,<br />not discovered later.
              </h2>
              <p style={{ fontSize: "14px", color: "var(--ink-2)", lineHeight: 1.7, maxWidth: "430px" }}>
                Each placement carries its eligible courses, minimum grade, required documents and whether a supervisor testimonial is needed. Students see their own eligibility before they apply; the placement office sees every submission against the same fields.
              </p>
              <div style={{ display: "flex", gap: "22px", marginTop: "24px", flexWrap: "wrap" }}>
                <div>
                  <div className="serif" style={{ fontSize: "28px" }}>6</div>
                  <div className="lbl">requirement fields</div>
                </div>
                <div>
                  <div className="serif" style={{ fontSize: "28px" }}>Auto</div>
                  <div className="lbl">checks on every upload</div>
                </div>
                <div>
                  <div className="serif" style={{ fontSize: "28px" }}>100%</div>
                  <div className="lbl">documents tracked</div>
                </div>
              </div>
            </div>

            <div className="reqcard">
              <div className="rh">
                <div>
                  <span className="lbl">Example listing · Government agency</span>
                  <h3 style={{ marginTop: "6px" }}>Data Analyst Intern</h3>
                  <div style={{ fontSize: "12px", color: "var(--muted)", marginTop: "3px" }}>
                    National Information Technology Authority
                  </div>
                </div>
                <span className="seal blue">
                  Open<br />12 Mar
                </span>
              </div>
              <div style={{ marginTop: "10px" }}>
                <div className="reqrow">
                  <div className="k">Courses</div>
                  <div className="doclist">
                    {["Statistics", "Computer Science", "Economics"].map((c) => (
                      <span key={c} className="doc">{c}</span>
                    ))}
                  </div>
                </div>
                <div className="reqrow">
                  <div className="k">Minimum grade</div>
                  <div>
                    <b style={{ fontSize: "12.5px" }}>Second Class Upper</b>{" "}
                    <span style={{ color: "var(--muted)", fontSize: "11px" }}>
                      · CGPA 3.3 and above
                    </span>
                  </div>
                </div>
                <div className="reqrow">
                  <div className="k">Documents</div>
                  <div className="doclist">
                    {["Transcript", "National ID", "Recommendation"].map((d) => (
                      <span key={d} className="doc">
                        <Icon name="doc" size={10} /> {d}
                      </span>
                    ))}
                  </div>
                </div>
                <div className="reqrow">
                  <div className="k">Testimonial</div>
                  <div>Required from a previous supervisor</div>
                </div>
                <div className="reqrow" style={{ borderBottom: 0 }}>
                  <div className="k">Eligibility</div>
                  <div>
                    <span className="tg green">You qualify</span>
                  </div>
                </div>
              </div>
              <div className="reqfoot">
                <span className="lbl">6 months · UGX 1,200,000 / month</span>
                <button
                  type="button"
                  className="btn btn-sm btn-solid"
                  onClick={() => go("placements")}
                >
                  Browse real listings
                </button>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="sec" style={{ paddingTop: 0 }}>
        <div className="wrap">
          <div className="sec-h">
            <div>
              <span className="lbl">03 — Latest</span>
              <h2 style={{ marginTop: "14px" }}>Current listed opportunities</h2>
            </div>
            <p>Recently published, currently open opportunities from verified organisations. Every listing shows its requirements and closing date.</p>
          </div>
          <div className="jcards">
            {latest.map((p) => (
              <PlacementCard key={p.id} placement={p} />
            ))}
          </div>
          <div style={{ display: "flex", justifyContent: "space-between", marginTop: "16px", flexWrap: "wrap", gap: "10px" }}>
            <span className="lbl">Showing {latest.length} of {formatCount(totalPlacements)} current opportunities</span>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => go("placements")}
            >
              Open the index <Icon name="arrow" size={12} />
            </button>
          </div>
        </div>
      </section>

      <section className="band-dark">
        <div className="wrap band-grid">
          <div>
            <span className="lbl">04 — For universities</span>
            <h2 style={{ marginTop: "12px" }}>
              Your placement office,<br />
              with a <em>record</em>.
            </h2>
            <p>Publish placements, set requirements once, verify documents and see which students are actually placed. Government and NGO listings feed the same index.</p>
            <div style={{ display: "flex", gap: "10px", marginTop: "24px", flexWrap: "wrap" }}>
              <button
                type="button"
                className="btn"
                style={{ borderColor: "var(--on-dark-rule)", color: "var(--on-dark)" }}
                onClick={() => go("universities")}
              >
                How it works
              </button>
              <button
                type="button"
                className="btn"
                style={{ borderColor: "transparent", color: "var(--on-dark-muted)" }}
                onClick={() => go("signin")}
              >
                Open a dashboard
              </button>
            </div>
          </div>
          <div className="mini">
            <div className="mh">
              <span className="lbl">Open now</span>
              <span className="lbl">Open</span>
            </div>
            {termRows.length === 0 ? (
              <div className="mrow"><div><b>New listings appear here</b><span>As organisations publish</span></div></div>
            ) : termRows.map((p) => (
              <div className="mrow" key={p.id}>
                <div><b>{p.title}</b><span>{orgLabel(p)} · {p.applicants} applicant{p.applicants === 1 ? "" : "s"}</span></div>
                <span className="v">{p.status}</span>
                <span className="v">{p.slots} slot{p.slots === 1 ? "" : "s"}</span>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="cta">
        <div className="wrap">
          <h2>
            List a placement. State the requirements.<br />
            Let the index do the rest.
          </h2>
          <div style={{ display: "flex", gap: "10px", flexWrap: "wrap" }}>
            <button
              type="button"
              className="btn btn-blue"
              onClick={() => go("signin")}
            >
              Sign in
            </button>
            <button
              type="button"
              className="btn"
              style={{ borderColor: "var(--on-dark-rule)", color: "var(--on-dark)" }}
              onClick={() => go("contact")}
            >
              Talk to the office
            </button>
          </div>
        </div>
      </section>
    </>
  );
}
