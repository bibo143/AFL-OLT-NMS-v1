# VSOL Mini 1600D — OID map and CLI quickstart

This is a working map of the SNMP and Telnet surfaces used by the collector.
Pin numbers vary by firmware; if yours differs, update
`backend/app/collectors/snmp_vsol.py`.

## SNMPv2c

Set the community in the device UI under "Management → SNMP".

| Purpose | OID | Notes |
|---|---|---|
| sysDescr | 1.3.6.1.2.1.1.1.0 | string |
| sysUpTime | 1.3.6.1.2.1.1.3.0 | timeticks / 100 = seconds |
| ifNumber | 1.3.6.1.2.1.2.1.0 | int |
| ifDescr | 1.3.6.1.2.1.2.2.1.2 | walk — interface descriptions |
| ifOperStatus | 1.3.6.1.2.1.2.2.1.8 | 1=up, 2=down, ... |

### GPON port table (firmware that uses enterprise 37954)

| Column | OID | Encoding |
|---|---|---|
| PON TX power | 1.3.6.1.4.1.37954.1.1.2.1.5 | int / 100 = dBm |
| PON RX power | 1.3.6.1.4.1.37954.1.1.2.1.6 | int / 100 = dBm |
| PON distance | 1.3.6.1.4.1.37954.1.1.2.1.7 | int meters |

The last two OID components are (slotIndex, portIdx). 0/1 = first card, port 1.

### GPON ONU table

| Column | OID |
|---|---|
| ONU serial | 1.3.6.1.4.1.37954.1.1.3.1.3 |
| ONU RX (dBm) | 1.3.6.1.4.1.37954.1.1.3.1.4 |
| ONU status | 1.3.6.1.4.1.37954.1.1.3.1.5 (1=up) |
| ONU distance | 1.3.6.1.4.1.37954.1.1.3.1.6 |

The last three OID components are (slot, port, onuIdx).

### Alternate enterprise base

Some firmwares publish under 1.3.6.1.4.1.34963 with slightly shifted layout.
Both trees are walked by `SnmpVSOLCollector`; whichever returns data wins.

## Telnet CLI

Default user: `admin`, password `admin`. *Change this immediately.*

The commands below are observed across multiple 1600D firmware versions:

```
show system                 # model + sw version
show card                   # service cards and status
show port state             # PON 0/<slot>/<port> UP|DOWN|EMPTY
show port optical           # TX dBm  RX dBm
show onu info               # PON 0/<slot>/<port>:<onuIdx>  SERIAL  ...
show onu optical            # RX dBm per ONU
```

Parser logic lives in `backend/app/collectors/telnet_fallback.py`. Patterns use
regex tolerant to whitespace differences.

## Failure modes to handle

- SNMP returns empty: walk timeout very common on busy OLTs. We attempt at
  3s with 1 retry; bump in `backend/.env` `SNMP_TIMEOUT_S` if you see no data.
- Telnet password changed locally: store it encrypted in `management_password_enc`.
- ONU flush: clearing a port is `ifAdminStatus down`; we do not auto-flap, but
  the threshold engine re-evaluates within the next poll cycle.
- Some firmwares "lose" certain OIDs at boot; we re-poll after 60s on error.

## Quick smoke test (Linux)

```bash
snmpwalk -v2c -c public 10.10.0.2 1.3.6.1.2.1.1.1.0
snmpbulkwalk -v2c -c public 10.10.0.2 1.3.6.1.4.1.37954.1.1.2 | head
```
