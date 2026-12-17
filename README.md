# Auto Spending Analyser

See where your money goes each month. Give it the PDF statements from your bank, and it sorts your spending into categories and makes a report you can open, keep or email.

It runs on your own computer (**Mac** or **Ubuntu**) and opens in your browser. Your statements stay with you, unless you choose to save them to your own private GitHub repository.

**Supported bank:** Raiffeisenbank (Czech Republic), statements in English or Czech, from November 2022 on.

![Setting up the app, changing a category and opening the report](docs/tour.gif)

*A quick tour with made-up data. Reading the first statements takes a few seconds, which is cut here.*

## Get started

You need an internet connection the first time.

1. **Download the app.** On this page, press **Code → Download ZIP**. Unpack it and put the folder somewhere it can stay, such as your Documents.
2. **Open a terminal in that folder.**
   - **Mac:** right-click the folder and choose *New Terminal at Folder* (it may be under *Services*).
   - **Ubuntu:** open the folder, right-click an empty spot and choose *Open in Terminal*.
3. **Type this and press Enter:**

   ```
   make start
   ```

The first start takes a minute or so. Then the app opens in your browser and asks:

- which folder your statements arrive in, for example Downloads
- where to keep your data (the suggested place is fine)
- which currency you spend in
- whether you want reports by email (you can do this later)

**Two things that will make life easier:**

- Run `make icon` once. After that you can open the app by clicking *Spending* on your Desktop (Mac) or in your applications menu (Ubuntu).
- Run `make demo` to look around with made-up data before adding your own.

To close the app, press **Quit** in its top right corner.

## Using it

1. **Download your statements as PDFs from your bank.** Include your savings accounts, so that money you save is not counted as spending. If a savings account has no statement, add its number under *Settings → Your accounts*.
2. **Add them.** Save them to the folder you chose and the app picks them up while it is open, or drop them onto the *Months* page. Your original files are only copied, and adding the same statement twice does no harm.

   <img src="docs/months.png" width="700" alt="The Months page, with a place to drop statements and the totals for each month">

3. **Check the categories.** Press *Check categories* next to a month. If something is wrong, pick another category. You can apply it to that one transaction or to everything from the same shop, past and future.

   <img src="docs/categories.png" width="700" alt="One month's transactions, each with a category you can change">

4. **Open the report.** It shows your income, expenses, what was left over, changes from the month before, trends, and large transactions.

   <img src="docs/report.png" width="700" alt="A spending report with totals, spending by category and a comparison with the month before">

On the *Categories* page you can add, rename and remove categories, and choose the words that put a transaction in each one.

The app compares each statement with the bank's own opening and closing balance and tells you if something does not add up.

Totals are in your main currency. Transactions in other currencies are listed separately and not added to them.

## Reports by email

Fill in *Settings → Email*. Most email providers want an **app password**, a separate password made just for this app:

- **Gmail:** turn on 2-Step Verification, then [create an app password](https://myaccount.google.com/apppasswords).
- **iCloud, Yahoo, Seznam and others:** look for "app password" in your account's security settings.

After saving, you can send a test email from the same page. You can also have each new month's report emailed automatically.

## Moving to another computer

Install the app on the new computer first, then use one of these:

**With a backup file**

1. On the old computer: *Settings → Download backup*.
2. Copy the file to the new computer.
3. On its welcome page: *I already used this on another computer*.

**With GitHub**

1. Create a free [GitHub](https://github.com) account and install [GitHub CLI](https://cli.github.com) on both computers.
2. On each one: *Settings → Connect GitHub*.
3. From then on, press *Save now* to send your changes and bring in those from the other computer.

Your email password is never included, so enter it again on the new computer.

## Your data and privacy

Everything is in one folder, called `SpendingAnalyser` in your home folder unless you chose another place:

| Folder | What is in it |
|---|---|
| `statements` | Copies of the PDFs you added |
| `reports` | A web page and a text version for each month |
| `settings` | Your categories and preferences |

After installation, the app goes online only when you ask it to: to send email, to save to GitHub, or to get exchange rates from the Czech National Bank if you show totals in more currencies.

> **Never put your statements in a copy (fork) of this project.** Copies of a public project are public too. *Connect GitHub* makes a separate, private repository called `my-spending-data`, and the app checks that it is still private before every upload.

## If something goes wrong

| What you see | What to do |
|---|---|
| `make: command not found` on Ubuntu | Run `sudo apt install make python3 python3-venv`, then `make start` again |
| Mac asks to install developer tools | Press *Install*, wait for it to finish, then run `make start` again |
| "Python 3.10 or newer is needed" | Follow the instructions shown below that message, then run `make start` again |
| The browser does not open | Go to <http://127.0.0.1:8765> yourself |
| "This is not a statement from a supported bank" | Use the PDF statement from the bank itself, not a scan or a payment confirmation |
| The app stopped working after you moved its folder | Delete the folder `.venv` inside it, then run `make start` and `make icon` again |

## Updating

Download the ZIP again, replace the old app folder, and run `make start` (and `make icon` if the folder's place or name changed). If you used `git clone`, run `make update` instead. Your data is kept separately and is not touched.

## All commands

| Command | What it does |
|---|---|
| `make start` | Open the app |
| `make icon` | Add something to click, so you do not need the terminal |
| `make demo` | Try it with made-up data |
| `make save` | Save your data to your private GitHub repository |
| `make report` | Print the latest month |
| `make email` | Email the latest report |
| `make update` | Get the newest version, if you used `git clone` |

For another month, add it to the end: `make report MONTH=2026-01`. This works with `make email` too.

## For developers

### Adding a bank

Each bank is one file. Use `src/spending_analyser/banks/raiffeisenbank_cz.py` as the example.

1. Write a class based on `BankReader` with two methods: `recognises` (is this first page from my bank?) and `read` (return a `Statement`).
2. Fill in the opening and closing balance if the statement prints them, so the app can check the result.
3. Add the class to `READERS` in `src/spending_analyser/banks/__init__.py`.
4. Add tests with made-up statements. Never commit a real one.

### Checks

`make test` runs the tests, `make check` checks style and types, and `make samples` recreates the made-up statements.

## Licence

[MIT](LICENSE)
