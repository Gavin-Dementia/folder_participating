# Init: start the documents of a repository

For a new repository, or one with hardly any documents. It writes the first few,
so that later ones have a place. Create nothing before the user has agreed to the
list in step 3.

1. Look at what is there: files, README, build files, `git log`. If this is not a
   git repository, say so and stop. If there are already four or more documents
   besides README, CLAUDE and the like, say that Check and "set up doc-sort here"
   fit better, and stop there unless the user still wants this.
2. Ask, in one message, what the repository does not show and the user has not
   said: what the project is for, how it is set up and run, what comes first, and
   any rule for working on it. Skip what you already know. An answer may be
   "not decided yet".
3. List the files you would create, each with its kind and one line on what it
   would say, and those that exist already: "exists, skipped". Ask whether to
   create them. Steps 2 and 3 can share a message when little is unknown.

   Answers to the questions are not a yes to the list. If the reply only answers,
   create nothing: show the list again with the answers worked in, and ask.

   | File | Kind | Holds |
   |---|---|---|
   | `CLAUDE.md` | rules | what the project is in a line or two, a pointer to `docs/README.md`, the rules the user gave |
   | `docs/README.md` | current | the index: each document, linked, with one line on what it holds |
   | `docs/setup.md` | current | requirements, how to install and run; submodules, if there are any |
   | `docs/todo.md` | todo | what is not done yet, first things first |
   | `.doc-sort.toml` | | the kinds of the files above and of any document already there |

   Leave out a file with nothing to say yet, and say why. Add no empty folders and
   no other documents: when there are more, Tidy sorts them.
4. Only after the user has said to create them, write them. In English unless the user wants otherwise,
   short, and only from the user's answers and what the repository shows. No
   made-up commands, versions or plans, no empty headings, no placeholders.
   Never overwrite or edit a file that exists. If neither the existing CLAUDE.md
   nor README.md leads to `docs/README.md`, show the line that would and ask about
   it separately.
5. Run the check. Fix what it finds in the files you wrote, and report the rest.
   Do not commit unless asked.
