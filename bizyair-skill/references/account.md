# API key, balance, top-up records and membership

Use this to check the API key and read the user's balance, top-up and gift records, and membership level. Every command is read-only and free.

## API key verification

Run `cli.py check` when setting up the API key, checking key status on request, or after a `NO_API_KEY` or authentication error. Normal tasks do not need a separate `check` call first. The key is read from `--api-key`, then the `BIZYAIR_API_KEY` environment variable, then the user key file (`~/.config/bizyair/api_key` on macOS/Linux, `$XDG_CONFIG_HOME/bizyair/api_key` if set, or `%APPDATA%\bizyair\api_key` on Windows). `source` in the output says which one was used (`cli`, `env`, or `file`).

| `status` | Do this |
|---|---|
| `ok` | Continue. |
| `no_key` | Ask the user to set `BIZYAIR_API_KEY` in their shell or system environment, or save the key in `~/.config/bizyair/api_key` (`chmod 600` on macOS/Linux; `%APPDATA%\bizyair\api_key` on Windows) when using agent tools that strip environment variables. Never ask them to paste the key into chat or write it into `config.json`. Run `check` again. |
| `invalid_key` | The key is wrong or expired. Ask for a new one. |
| `no_balance` | The key works but the balance is zero or negative (negative means overdrawn). Tell the user to top up on bizyair.ai before anything is run. |
| `balance_unreadable` | The key is accepted but the balance could not be read. Run `wallet` and look at it. |
| `request_failed` | Network or server error, not a key problem. Retry later; do not ask for a new key. |

## Command lookup

| The user wants | Command | Note |
|---|---|---|
| Balance | `cli.py wallet` | Prints one summary line in US dollars (recharged + gift total), plus a verdict line when the balance is negative or unreadable. Give the user the summary in US dollars (never mention internal credits). A balance shown as `—` means the field is missing, not zero. |
| Top-up and gift records | `cli.py credits` | Amount in US dollars, date and expiry per record. Give the expiry. |
| Current membership level | `cli.py plan` | Level, balance in US dollars, gift-balance expiry, and the top-up still needed for the next tier. Add `--with-tiers` for the tier table. |
| All membership tiers | `cli.py plan-tiers` | Each tier's top-up threshold in USD, with the current one marked. |

## Parameters

Every command here takes `--api-key <key>` for one call. Every command except `check` takes `--reply-format` (`markdown` default, `json`).

| Command | Flags |
|---|---|
| `check` | `--api-key` only. Prints JSON. |
| `plan` | `--with-tiers`. |
| `wallet`, `plan-tiers` | none beyond the common ones. |
| `credits` | `--limit` (records to return, default 20). |

## Limitations

- Top up or buy a membership. The user does it on bizyair.ai.
- List the spending of past calls. `credits` is only top-ups and gifts. A run's cost is on that run's own `RESULT:` line, and it also includes other tasks running at the same time.
