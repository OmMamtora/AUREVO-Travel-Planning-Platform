
"use client";

import { useState } from "react";

type Destination = {
  name: string;
  country: string;
  description: string;
  image: string;
  tag: string;
};

type DestinationExplorerProps = {
  destinations: Destination[];
};

export default function DestinationExplorer({
  destinations,
}: DestinationExplorerProps) {
  const [search, setSearch] = useState("");

  const filteredDestinations = destinations.filter((destination) => {
    const searchableText = [
      destination.name,
      destination.country,
      destination.description,
      destination.tag,
    ]
      .join(" ")
      .toLowerCase();

    return searchableText.includes(search.trim().toLowerCase());
  });

  return (
    <>
      <div className="destination-search-wrap">
        <input
          type="search"
          className="destination-search-input"
          placeholder="Search destinations, countries or experiences..."
          aria-label="Search destinations"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />

        <span className="destination-search-count">
          {filteredDestinations.length} destinations
        </span>
      </div>

      {filteredDestinations.length > 0 ? (
        <div className="destination-grid">
          {filteredDestinations.map((destination, index) => (
            <a
              className={`destination-card destination-card-${index + 1}`}
              href={`/plan-trip?destination=${encodeURIComponent(destination.name)}`}
              key={destination.name}
            >
              <div
                className="destination-image"
                style={{
                  backgroundImage: `url("${destination.image}")`,
                }}
              />

              <div className="destination-overlay" />

              <span className="destination-tag">
                {destination.tag}
              </span>

              <div className="destination-info">
                <span>{destination.country}</span>
                <h3>{destination.name}</h3>
                <p>{destination.description}</p>
              </div>

              <span className="card-arrow" aria-hidden="true">
                ↗
              </span>
            </a>
          ))}
        </div>
      ) : (
        <div className="destination-empty">
          <h3>No destinations found</h3>
          <p>Try searching for another destination or country.</p>

          <button type="button" onClick={() => setSearch("")}>
            Clear search
          </button>
        </div>
      )}
    </>
  );
}
