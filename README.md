# Sundial

A time projection add-on for multi-agent setups. Agents tend to quote how long a job will take from a sender's guess or their own feel. Language models are known to overshoot task durations badly. Sundial makes every time estimate say what it is based on, and learns from finished jobs.

## How it works

Every estimate carries one basis, best available first:

- **LIVE**: the job is running. Remaining time = units left x measured seconds per unit so far.
- **HISTORY**: the same kind of job finished before. Typical (P50) and slow-day (P90) from measured seconds per unit.
- **SENDER**: no history. The requester's guess, labelled UNVERIFIED, scaled by how that requester's past guesses compared with reality.
- **UNKNOWN**: nothing to go on. Say so and measure the first run.

Rules it enforces: never repeat someone else's guess as your own number; always give a typical and a slow-day time; count progress in work units (items, frames, calls), never in stages.

## Use

Plain Python 3, standard library only, one JSON-lines ledger. Set `TPM_LEDGER` to choose the ledger file.

```
python3 tpm.py forecast --kind render-batch --units 300 --sender agent-a --sender-low-s 3600 --sender-high-s 5400
python3 tpm.py live --kind render-batch --units-total 300 --units-done 150 --elapsed-s 860
python3 tpm.py record --job JOB-001 --kind render-batch --units 300 --actual-s 1691 --pred-p50-s 6300 --pred-source SENDER --sender agent-a --sender-mid-s 6300
python3 tpm.py report
```

Call `record` from whatever tells you a job finished, `forecast` before you quote a time, and `live` during a run.

## Example

`examples/ledger.jsonl` holds five real job measurements with requester names replaced. In that data the four guess-based predictions ran 2.6 to 8 times longer than the jobs took (one of those jobs failed); with history, Sundial's forecast for the next run was 28 minutes against 32 actual.

## Status

Beta, version 0.1.

## License

MIT. Written by The Balladeer.

Built with the Gunslinger multi-agent orchestrator.
Developer credit: [github.com/indicaindependent/ka-tet](https://github.com/indicaindependent/ka-tet)
