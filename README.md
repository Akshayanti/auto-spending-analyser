# Auto Spending Analyser

See where your money goes each month. Give it the PDF statements from your bank, and it sorts your spending into categories and makes a report you can open, keep or email.

It runs on your own computer, on **Mac** and **Ubuntu**. Your statements are not uploaded anywhere unless you choose to save them to your own private GitHub repository.

**Banks:** Raiffeisenbank (Czech Republic), statements in English or Czech from November 2022 on.

## Get started

1. **Download it.** On this page press **Code → Download ZIP** and unpack it.
2. **Open a terminal in that folder.**
   - Mac: right-click the folder and choose *New Terminal at Folder*.
   - Ubuntu: right-click inside the folder and choose *Open in Terminal*.
3. **Type this and press Enter:**

   ```
   make start
   ```

The app opens in your browser and asks a few questions, such as which folder your statements arrive in. The first start takes a minute. If something is missing on your computer, it tells you what to install.

To open it without the terminal from then on, run `make icon` once.

To look around first with made-up data, run `make demo`.

## What you can do

- **Add statements** by dropping them in, or let the app pick them up from a folder such as Downloads. Include your savings accounts, so money you save is not counted as spending. If one has no statement, add its number under *Settings → Your accounts*.
- **Open the report** for any month: income, expenses, what was left over, trends, large transactions and changes from the month before.
- **Correct a category** once, and it applies to everything from that shop, past and future.
- **Make your own categories** and choose the words that match them.
- **Email reports** to yourself, automatically if you like.

Each statement is checked against the bank's own opening and closing balance. If something does not add up, the app tells you instead of showing a wrong total quietly.

## Moving to another computer

Either way, install the app on the new computer first.

- **With a file:** *Settings → Download backup* on the old computer. On the new one, choose *I already used this on another computer* on the welcome page.
- **With GitHub:** *Settings → Connect GitHub* on both. After that, *Save now* (or `make save`) sends your changes and brings in those from your other computer.

The email password is never included, so enter it again on the new computer.

## Your data

Everything is in one folder, `SpendingAnalyser` in your home folder unless you chose another:

| Folder | What is in it |
|---|---|
| `statements` | The PDFs you added |
| `reports` | A web page and a text version for each month |
| `settings` | Your categories and preferences |

**Do not put your statements in a fork of this project.** Forks of a public project are public too. *Connect GitHub* makes a separate private repository called `my-spending-data`, and the app checks that it is still private before every upload.

## All commands

| Command | What it does |
|---|---|
| `make start` | Open the app |
| `make icon` | Add an icon to the Desktop (Mac) or applications menu (Ubuntu) |
| `make demo` | Try it with made-up data |
| `make save` | Save your data to your private GitHub repository |
| `make report` | Print the latest month; add `MONTH=2026-01` for another |
| `make email` | Email the latest report; `MONTH=` works here too |
| `make update` | Get the newest version (if you used `git clone`) |

If you downloaded the ZIP, update by downloading it again. Your data is kept separately and stays as it is.

## Adding another bank

A bank is one file. Copy the shape of `src/spending_analyser/banks/raiffeisenbank_cz.py`:

1. Write a class based on `BankReader` with `recognises` (is this first page from my bank?) and `read` (return a `Statement`).
2. Fill in the opening and closing balance if the statement prints them, so the app can check the result.
3. Add it to `READERS` in `src/spending_analyser/banks/__init__.py`.
4. Add tests with made-up statements. Never commit a real one.

`make test` runs the tests and `make check` checks style and types.

## Licence

[MIT](LICENSE)
