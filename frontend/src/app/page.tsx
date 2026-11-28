// import SiteHeader from "@/components/home/SiteHeader";
import DestinationExplorer from "@/components/home/DestinationExplorer";


const destinations = [
  {
    name: "Amalfi Coast",
    country: "Italy",
    description: "Coastal escapes and Mediterranean charm",
    image:
      "https://images.unsplash.com/photo-1533587851505-d119e13fa0d7?auto=format&fit=crop&w=1000&q=85",
    tag: "Coastal escape",
  },
  {
    name: "Kyoto",
    country: "Japan",
    description: "Tradition, temples and quiet streets",
    image:
      "https://images.unsplash.com/photo-1493976040374-85c8e12f0c0e?auto=format&fit=crop&w=1000&q=85",
    tag: "Cultural journey",
  },
  {
    name: "Swiss Alps",
    country: "Switzerland",
    description: "Mountain air and breathtaking views",
    image:
      "https://images.unsplash.com/photo-1531366936337-7c912a4589a7?auto=format&fit=crop&w=1000&q=85",
    tag: "Nature retreat",
  },
];

const experiences = [
  {
    title: "Slow escapes",
    description: "Take the scenic route. Find time to unwind.",
    image:
      "https://images.unsplash.com/photo-1470770841072-f978cf4d019e?auto=format&fit=crop&w=1000&q=85",
  },
  {
    title: "Culture & heritage",
    description: "Discover the stories behind every place.",
    image:
      "https://images.unsplash.com/photo-1516483638261-f4dbaf036963?auto=format&fit=crop&w=1000&q=85",
  },
  {
    title: "Into the wild",
    description: "Find extraordinary moments in nature.",
    image:
      "https://images.unsplash.com/photo-1464822759023-fed622ff2c3b?auto=format&fit=crop&w=1000&q=85",
  },
];

export default function Home() {
  return (
    <main>
      <header className="site-header">
        <a className="brand" href="/" aria-label="AUREVO home">
          AUREVO<span>.</span>
        </a>

        <nav className="main-nav" aria-label="Main navigation">
          <a className="nav-active" href="/explore">Explore</a>
          <a href="/plan-trip">Plan a trip</a>
          <a href="/trips">My journeys</a>
        </nav>

        <div className="header-actions">
          <a className="login-link" href="/login">Log in</a>
          <a className="button button-small" href="/register">
            Get started <span aria-hidden="true">↗</span>
          </a>
        </div>
      </header>

      <section className="hero">
        <div className="hero-image" />
        <div className="hero-shade" />

        <div className="hero-content">
          <span className="eyebrow hero-eyebrow">
            <span className="eyebrow-line" />
            A MORE THOUGHTFUL WAY TO TRAVEL
          </span>

          <h1>
            Travel beyond
            <br />
            <em>ordinary.</em>
          </h1>

          <p>
            Your world. Your journey. Powered by AI.
            <br />
            Discover places worth remembering and journeys
            worth taking.
          </p>

          <div className="hero-actions">
            <a className="button button-light" href="/explore">
              Explore destinations <span aria-hidden="true">↗</span>
            </a>
            <a className="hero-text-link" href="/plan-trip">
              Plan with AI <span aria-hidden="true">→</span>
            </a>
          </div>
        </div>

        <div className="hero-caption">
          <span>POSITANO, ITALY</span>
          <span>40°37&apos; N&nbsp; 14°29&apos; E</span>
        </div>

        <div className="hero-scroll">
          <span />
          SCROLL TO DISCOVER
        </div>
      </section>

      <section className="intro-section section-shell">
        <div>
          <span className="eyebrow">THE WORLD, YOUR WAY</span>
          <h2>
            There is a whole world
            <br />
            <em>waiting for you.</em>
          </h2>
        </div>

        <div className="intro-copy">
          <p>
            Not just another trip. A journey that feels like yours.
            Explore inspiring destinations, find experiences that
            speak to you, and let AUREVO bring it all together.
          </p>
          <a className="underlined-link" href="/explore">
            Discover the possibilities <span>↗</span>
          </a>
        </div>
      </section>

      {/* <section className="destinations-section section-shell">
        <div className="section-heading">
          <div>
            <span className="eyebrow">A LITTLE INSPIRATION</span>
            <h2>Places to <em>fall for.</em></h2>
          </div>
          <a className="underlined-link" href="/explore">
            View all destinations <span>↗</span>
          </a>
        </div>

        <div className="destination-grid">
          {destinations.map((destination, index) => (
            <a
              className={`destination-card destination-card-${index + 1}`}
              href="/plan-trip"
              key={destination.name}
            >
              <div
                className="destination-image"
                style={{ backgroundImage: `url("${destination.image}")` }}
              />
              <div className="destination-overlay" />
              <span className="destination-tag">{destination.tag}</span>
              <div className="destination-info">
                <span>{destination.country}</span>
                <h3>{destination.name}</h3>
                <p>{destination.description}</p>
              </div>
              <span className="card-arrow" aria-hidden="true">↗</span>
            </a>
          ))}
        </div>
      </section> */}


      <section className="destinations-section section-shell" id="destinations">
        <div className="section-heading">
          <div>
            <span className="eyebrow">A LITTLE INSPIRATION</span>
            <h2>
              Places to <em>fall for.</em>
            </h2>
          </div>

          <a className="underlined-link" href="/explore">
            View all destinations <span>↗</span>
          </a>
        </div>

        <DestinationExplorer destinations={destinations} />
      </section>


      <section className="experience-section">
        <div className="section-shell">
          <div className="section-heading">
            <div>
              <span className="eyebrow">TRAVEL YOUR OWN WAY</span>
              <h2>What does your <em>journey feel like?</em></h2>
            </div>
            <p className="heading-description">
              Every traveller is different. Find the kind of experience
              that makes you want to pack your bags.
            </p>
          </div>

          <div className="experience-grid">
            {experiences.map((experience) => (
              <a
                href="/plan-trip"
                className="experience-card"
                key={experience.title}
              >
                <div
                  className="experience-image"
                  style={{ backgroundImage: `url("${experience.image}")` }}
                />
                <div className="experience-card-content">
                  <h3>{experience.title}</h3>
                  <p>{experience.description}</p>
                  <span aria-hidden="true">↗</span>
                </div>
              </a>
            ))}
          </div>
        </div>
      </section>

      <section className="ai-section section-shell">
        <div className="ai-image">
          <div className="ai-image-caption">
            <span>LESS PLANNING.</span>
            <span>MORE LIVING.</span>
          </div>
        </div>

        <div className="ai-content">
          <span className="eyebrow">INTRODUCING AUREVO AI</span>
          <h2>
            Your next great
            <br />
            journey starts
            <br />
            <em>with an idea.</em>
          </h2>
          <p>
            Tell us where you want to go, what you love, and how
            you like to travel. AUREVO helps turn your ideas into
            a thoughtful, personalised travel plan.
          </p>
          <ul className="ai-benefits">
            <li><span>✓</span> Journeys shaped around you</li>
            <li><span>✓</span> Day-by-day itinerary suggestions</li>
            <li><span>✓</span> Ideas that respect your budget</li>
          </ul>
          <a className="button" href="/plan-trip">
            Create your journey <span aria-hidden="true">↗</span>
          </a>
          <span className="ai-note">Your journey. Your pace. Your way.</span>
        </div>
      </section>

      <section className="closing-section">
        <div className="closing-background" />
        <div className="closing-content">
          <span className="eyebrow">THE WORLD IS WAITING</span>
          <h2>
            Make room for
            <br />
            <em>the extraordinary.</em>
          </h2>
          <p>Your next story is waiting to be written.</p>
          <a className="button button-light" href="/register">
            Begin your journey <span aria-hidden="true">↗</span>
          </a>
        </div>
      </section>

      <footer className="site-footer">
        <div className="footer-main">
          <div className="footer-brand">
            <a className="brand" href="/">AUREVO<span>.</span></a>
            <p>Travel Beyond Ordinary.</p>
            <span>Your World. Your Journey. Powered by AI.</span>
          </div>

          <div className="footer-links">
            <div>
              <h4>Explore</h4>
              <a href="/explore">Destinations</a>
              <a href="/plan-trip">Plan a trip</a>
              <a href="/trips">My journeys</a>
            </div>
            <div>
              <h4>Your account</h4>
              <a href="/login">Log in</a>
              <a href="/register">Get started</a>
            </div>
          </div>
        </div>

        <div className="footer-bottom">
          <span>© 2026 AUREVO. Made for the love of travel.</span>
          <span>Travel Beyond Ordinary.</span>
        </div>
      </footer>
    </main>
  );
}
