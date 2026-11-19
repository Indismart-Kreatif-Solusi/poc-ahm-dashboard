# ERD

> Auto-generated oleh orm2mermaid.py — jangan edit manual.

```mermaid
erDiagram
    cameras {
        Integer id PK
        AutoString(100) name "NOT NULL"
        AutoString(500) stream_url
        Boolean is_online "NOT NULL"
    }
    zones {
        Integer id PK
        AutoString(100) name "NOT NULL"
        AutoString(16) zone_type "NOT NULL"
        Integer capacity
    }
    crowd_events {
        BigInteger id PK
        DateTime occurred_at "NOT NULL"
        Integer zone_id FK "NOT NULL"
        Integer camera_id FK "NOT NULL"
        AutoString(3) direction "NOT NULL"
    }
    safe_zone_events {
        BigInteger id PK
        DateTime occurred_at "NOT NULL"
        Integer zone_id FK "NOT NULL"
        Integer camera_id FK "NOT NULL"
        AutoString(500) snapshot_url
    }
    zones ||--o{ crowd_events : "zone_id"
    cameras ||--o{ crowd_events : "camera_id"
    zones ||--o{ safe_zone_events : "zone_id"
    cameras ||--o{ safe_zone_events : "camera_id"
```
