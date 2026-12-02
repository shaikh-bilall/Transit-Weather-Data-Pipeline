-- =============================================================================
-- Winnipeg Transit Times Affected by Weather Conditions — schema (SQLite)
--
-- This file is the interface between the two projects:
--   * Transit-Weather-Data-Pipeline writes one CSV per table (except
--     CategoryLookUp) under data/db/, shaped exactly like the tables below.
--   * Transit-Weather-DB-Interface loads those files into this schema.
-- The pipeline reads its own copy, contract/schema.sql; keep it in sync with Transit-Weather-DB-Interface/src/main/resources/schema.sql.
--
-- CSV contract (enforced by the pipeline's validators):
--   * Location: data/db/<Table>.csv, or monthly shards data/db/<Table>-YYYY-MM.csv.
--   * Header row = column names exactly as declared here. Every NOT NULL column must
--     be present. A column the database fills itself (TimeAndWeather.Category) is left out.
--   * UTF-8, no byte-order mark, comma-separated, RFC 4180 quoting.
--   * An empty field means NULL. Every column a CSV holds is NOT NULL, so no field
--     is empty (TimeAndWeather.Category, filled by the database, is left out).
--   * DATE = 'YYYY-MM-DD'; TIME = 'HH:MM:SS' (24-hour). Hourly time points
--     (TimeAndWeather.Time, Performance.Time, PassUp.Time) are 'HH:00:00', and
--     Performance.Time / PassUp.Time are the hour of ScheduledTime / PassUpTime.
--   * Primary keys are unique and non-null; every foreign key value exists in the
--     referenced table's file.
--
-- Changes from the Stage 3 relational schema:
--   * TimeAndWeather.Visibility is dropped: the weather source has no such column.
--   * Neighborhood keeps the source ID and the boundary polygon (WKT).
--   * BusStop keeps the stop name. StopNumber is text so leading zeros survive.
--   * Performance PK adds Deviation: the source has distinct observations that
--     share all the other key attributes.
--   * PassUp PK is PassUpID: the source has events that share Date+PassUpTime.
--   * BusRoute has no RouteName. Its rows are each route's trip destinations
--     (GTFS trips.txt headsigns), unioned over each academic year's archives.
--     Performance and PassUp rows keep the BusRoute destination that their
--     route's destination matches (exactly, or by one partial match within the
--     same route); a row that matches no destination, or several, is not loaded.
--   * StoppedAt is added (it's in the design but was missing from the draft).
--   * CategoryLookUp is owned by the database: its rows are defined below, and
--     a trigger classifies each TimeAndWeather hour on insert.
--
-- SQLite only enforces foreign keys after:  PRAGMA foreign_keys = ON;
-- fixme: SQLite-specific syntax to revisit on the move to the remote server:
--   "WITHOUT ROWID" (stores Performance in its PK B-tree, about half the disk)
--   and the trigger body.
-- =============================================================================

DROP TABLE IF EXISTS PassUp;
DROP TABLE IF EXISTS Performance;
DROP TABLE IF EXISTS StoppedAt;
DROP TABLE IF EXISTS BusStop;
DROP TABLE IF EXISTS BusRoute;
DROP TABLE IF EXISTS Neighborhood;
DROP TABLE IF EXISTS TimeAndWeather;
DROP TABLE IF EXISTS CategoryLookUp;

-- Each category is one continuous interval [StartTime, EndTime) on the 24-hour
-- clock. An interval with StartTime > EndTime wraps past midnight.
CREATE TABLE CategoryLookUp (
    Category    VARCHAR(20) NOT NULL PRIMARY KEY,
    StartTime   TIME        NOT NULL,
    EndTime     TIME        NOT NULL,
    CHECK (StartTime <> EndTime)
);

INSERT INTO CategoryLookUp (Category, StartTime, EndTime) VALUES
    ('Peak',     '08:00:00', '18:00:00'),
    ('Off-Peak', '18:00:00', '08:00:00');

CREATE TABLE TimeAndWeather (
    Date          DATE        NOT NULL,
    Time          TIME        NOT NULL,          -- hourly time point
    Category      VARCHAR(20),                   -- set by trg_TimeAndWeather_category
    Temperature   FLOAT       NOT NULL,          -- degrees Celsius
    SnowOnGround  FLOAT       NOT NULL,          -- cm
    WindChill     FLOAT       NOT NULL,
    Precipitation FLOAT       NOT NULL,          -- mm
    PRIMARY KEY (Date, Time),
    FOREIGN KEY (Category) REFERENCES CategoryLookUp (Category)
);

-- Classifies each new hour with the CategoryLookUp interval that contains it.
CREATE TRIGGER trg_TimeAndWeather_category
AFTER INSERT ON TimeAndWeather
WHEN NEW.Category IS NULL
BEGIN
    UPDATE TimeAndWeather
    SET Category = (
        SELECT c.Category
        FROM CategoryLookUp c
        WHERE (c.StartTime < c.EndTime AND NEW.Time >= c.StartTime AND NEW.Time < c.EndTime)
           OR (c.StartTime > c.EndTime AND (NEW.Time >= c.StartTime OR NEW.Time < c.EndTime))
        ORDER BY c.Category
        LIMIT 1
    )
    WHERE Date = NEW.Date AND Time = NEW.Time;
END;

CREATE TABLE Neighborhood (
    Name            VARCHAR(100) NOT NULL PRIMARY KEY,
    NeighborhoodID  INTEGER      NOT NULL UNIQUE,
    Polygon         TEXT         NOT NULL         -- WKT (MULTI)POLYGON in GPS longitude/latitude degrees
);

CREATE TABLE BusStop (
    StopNumber       VARCHAR(10)  NOT NULL PRIMARY KEY,
    StopName         VARCHAR(150) NOT NULL,
    Latitude         FLOAT        NOT NULL,
    Longitude        FLOAT        NOT NULL,
    NeighborhoodName VARCHAR(100) NOT NULL,       -- Contains: total participation
    FOREIGN KEY (NeighborhoodName) REFERENCES Neighborhood (Name)
);

CREATE TABLE BusRoute (
    RouteNumber      VARCHAR(10)  NOT NULL,
    RouteDestination VARCHAR(100) NOT NULL,       -- a GTFS trip headsign
    PRIMARY KEY (RouteNumber, RouteDestination)
);

CREATE TABLE StoppedAt (
    RouteNumber      VARCHAR(10)  NOT NULL,
    RouteDestination VARCHAR(100) NOT NULL,
    StopNumber       VARCHAR(10)  NOT NULL,
    PRIMARY KEY (RouteNumber, RouteDestination, StopNumber),
    FOREIGN KEY (RouteNumber, RouteDestination) REFERENCES BusRoute (RouteNumber, RouteDestination),
    FOREIGN KEY (StopNumber) REFERENCES BusStop (StopNumber)
);

CREATE TABLE Performance (
    RouteNumber      VARCHAR(10)  NOT NULL,
    RouteDestination VARCHAR(100) NOT NULL,
    StopNumber       VARCHAR(10)  NOT NULL,
    Date             DATE         NOT NULL,
    Time             TIME         NOT NULL,       -- hourly time point of ScheduledTime
    ScheduledTime    TIME         NOT NULL,
    Deviation        INTEGER      NOT NULL,       -- seconds; < 0 means late
    PRIMARY KEY (RouteNumber, RouteDestination, StopNumber, Date, Time, ScheduledTime, Deviation),
    FOREIGN KEY (RouteNumber, RouteDestination) REFERENCES BusRoute (RouteNumber, RouteDestination),
    FOREIGN KEY (StopNumber) REFERENCES BusStop (StopNumber),
    FOREIGN KEY (RouteNumber, RouteDestination, StopNumber)
        REFERENCES StoppedAt (RouteNumber, RouteDestination, StopNumber),
    FOREIGN KEY (Date, Time) REFERENCES TimeAndWeather (Date, Time)
) WITHOUT ROWID;

CREATE TABLE PassUp (
    PassUpID         INTEGER      PRIMARY KEY,
    PassUpType       VARCHAR(50)  NOT NULL,
    Date             DATE         NOT NULL,
    PassUpTime       TIME         NOT NULL,       -- actual event time
    Time             TIME         NOT NULL,       -- hourly time point (OccursOn)
    Longitude        FLOAT        NOT NULL,
    Latitude         FLOAT        NOT NULL,
    RouteNumber      VARCHAR(10)  NOT NULL,
    RouteDestination VARCHAR(100) NOT NULL,
    NeighborhoodName VARCHAR(100) NOT NULL,
    FOREIGN KEY (Date, Time) REFERENCES TimeAndWeather (Date, Time),
    FOREIGN KEY (RouteNumber, RouteDestination) REFERENCES BusRoute (RouteNumber, RouteDestination),
    FOREIGN KEY (NeighborhoodName) REFERENCES Neighborhood (Name)
);
