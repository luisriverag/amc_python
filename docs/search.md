# Search expressions

A search expression is a condition. The catalog shows the movies that match it.

```text
[Year] >= 2000 and [Director] <-- "Scott"
```

The language is the one of Ant Movie Catalog, with some additions. You can paste
expressions from the original program.

Filtering selects the matching records. [Natural sorting](web-natural-order.md)
controls the order of those results. For a link that opens another website
with the selected movie's title or year, use [Search site links](web-search-sites.md).
URL templates substitute movie fields into the address.

## Where to use it

- **Desktop:** **Advanced Search…** next to the search box. The window checks the text while you
  type. Lists insert fields, operators, functions and examples at the cursor. Saved filters keep
  the expression.
- **Web:** More filters → Advanced search. **Field names and operators** lists every part.
  Exports of the filtered list, printing and groups use the expression too.
- **Command line:** `amc search --expression`, and the same option for `list`, `groups`, `stats`,
  the `export-` commands, `sort-extras` and `run-script`. `amc search-help` prints the lists of
  this page with your own custom fields.
- **HTTP API:** `GET /api/v1/movies?expression=…`. A mistake returns status 400 and a message.
- **MCP:** the `expression` value of `search_movies`. The tool `search_help` returns the lists.

## Examples

- Movies since 2000 by a director: `[Year] >= 2000 and [Director] <-- "Scott"`
- Good movies not yet watched: `([Rating] > 7 or [UserRating] > 7) and [DateWatched] = ""`
- Checked movies from other countries: `[Checked] and not [Country] = "USA"`
- Movies on loan that were lent before: `[Loaned] and [LoanCount] > 1`
- Movies without a picture: `not [HasPicture]`
- Movies with a red or orange tag: `[ColorTag] = 1 or [ColorTag] = 2`
- Movies with an Extra of this name: `[ETitle] <-- "making of"`
- Favorites viewed more than once: `[Favorite] and [Viewings] >= 2`
- Movies added in the last 30 days: `today() - [DateAdded] < 30`
- Titles that end with a number: `[Title] <== "(?i)^the .* [0-9]+$"`

## Values

- A field stands between square brackets: `[Title]`. Capitals do not matter.
- Text stands between double quotes: `"Blade Runner"`. Write `""` for a quote inside the text.
  Words without quotes also work: `[Director] = Ridley Scott`. Use quotes for text with signs,
  such as `"Spider-Man"`.
- `\"`, `\n`, `\t` and `\\` work in text, but not in regular expressions. A full Windows path such
  as `"C:\Movies\new"` needs no change. For a part of a path, write `\\` for each backslash.
- Numbers: `8`, `8.5` or `8,5`. Inside the brackets of a function a comma separates two values.
- Dates: `2020-01-31`, `"2020-01-31"`, `"31/01/2020"` or `"31.01.2020"`. The day comes before the
  month. If that is impossible, the month comes first.
- `true` and `false`.
- An empty field equals `""`: `[Country] = ""`. An empty number is never larger or smaller than
  another number, so `[Year] < 1980` leaves out movies without a year.

## Operators

- `and` And: `[Year] >= 1990 and [Country] = "France"`
- `or` Or: `[Country] = "France" or [Country] = "Spain"`
- `not` Not: `not [Country] = "USA"`
- `=` Is equal to: `[Director] = "Fritz Lang"`
- `<>` Is different from: `[Comments] <> ""`
- `<--` Contains: `[Actors] <-- "Helm"`
- `<==` Matches a regular expression: `[Title] <== "^(The|A) .*"`
- `>` Is greater than: `[Rating] > 7.5`
- `>=` Is greater than or equal to: `[DateAdded] >= "2020-01-31"`
- `<` Is less than: `[Length] < 100`
- `<=` Is less than or equal to: `[Year] <= 1980`
- `+` Add, or join text: `[Director] + " " + [Year] = "Fritz Lang 1927"`
- `-` Subtract: `[Rating] - [UserRating] > 1`
- `*` Multiply: `[Rating] * 10 >= 85`
- `/` Divide: `[Length] / 60 = 2`
- `%` Remainder: `[Year] % 10 = 0`
- `(bool)` Read as yes or no: `(bool)"true" = [Checked]`
- `(date)` Read as a date: `(date)"31/01/2020" <= [DateAdded]`
- `(int)` Read as a whole number: `(int)[Rating] = 8`
- `(float)` Read as a number: `(float)[MediaLabel] > 10`
- `(string)` Read as text: `(string)[Rating] <-- ".5"`
- `(eval)` Calculate the text of a field: `(eval)[Size] > 1400`
- `?` If the left side is true: `([Year] < 1980 ? "old" : "new") = "old"`
- `:` Otherwise, or if the left side fails: `((int)[MediaLabel] > 10) : false`
- `()` Group conditions: `([Year] < 1980 or [Year] > 2000) and [Country] = "USA"`
- `""` Text: `[Title] = "Metropolis"`

These come first to last:

1. casts such as `(int)`, from right to left
2. `*` `/` `%`
3. `+` `-`
4. comparisons: `=` `<>` `<` `<=` `>` `>=` `<--` `<==`
5. `not`
6. `and`
7. `or`
8. `?` and `:`, from left to right

Use brackets when you are not sure.

- Comparing text ignores capitals but not accents. `plain()` removes accents.
- `<--` finds a part of a text. There are no `*` or `?` wildcards. Use `<==` for patterns.
- `<==` finds a [regular expression](https://docs.python.org/3/library/re.html#regular-expression-syntax)
  anywhere in the text. Capitals matter. Start the pattern with `(?i)` to ignore them. A point also
  matches the end of a line.
- `+` adds numbers and joins text: `5 + 3` is 8 and `"5" + 3` is `53`.
- A whole number divided by a whole number gives a whole number: `7 / 2` is 3 and `7 / 2.0` is 3.5.
- A date plus or minus a number is a date. A date minus a date is a number of days.
- `(eval)` reads the text of a field as an expression. For example `(eval)[Size]` adds the sizes
  in `700+699`.

A part that cannot be calculated has no result, such as `(int)"abc"` or a division by zero. The
movie then does not match, not even with `not`. Put `:` after the part to give another value:
`((int)[MediaLabel] > 10) : false`.

## Functions

- `number()` Convert to a number: `number([MediaLabel]) > 10`
- `date()` Convert to a date: `date("2020-01-31") <= [DateAdded]`
- `year()` Year of a date: `year([DateWatched]) = 2021`
- `month()` Month of a date: `month([DateWatched]) = 12`
- `today()` The date of today: `today() - [DateAdded] > 30`
- `length()` Length of text: `length([Description]) > 100`
- `upper()` Capital letters: `upper([Title]) = "METROPOLIS"`
- `lower()` Small letters: `lower([MediaType]) <== "^(dvd|blu-ray)$"`
- `plain()` Without accents: `plain([Title]) <-- "amelie"`
- `concat(, )` Join texts: `concat([Country], "-", [Year]) = "Germany-1927"`
- `if(, , )` Choose between two values: `if([Length] > 120, "long", "short") = "short"`
- `any()` At least one Extra: `any([ECategory] = "Trailer" and [EChecked])`
- `all()` Every Extra: `all([EChecked])`
- `none()` No Extra: `none([ECategory] = "Trailer")`
- `count()` Number of Extras: `count([ECategory] = "Trailer") >= 2`

These functions are an addition of AMC Python. An empty value is no error for them: `number("abc")`
is empty.

## Fields

`[Actors]`, `[AudioBitrate]`, `[AudioFormat]`, `[Borrower]`, `[Category]`,
`[Certification]`, `[Checked]`, `[ColorTag]`, `[Comments]`, `[Composer]`, `[Country]`,
`[Date]`, `[DateWatched]`, `[Description]`, `[Director]`, `[FilePath]`, `[Size]`,
`[Framerate]`, `[HasPicture]`, `[Languages]`, `[Length]`, `[Disks]`, `[MediaLabel]`,
`[MediaType]`, `[Number]`, `[NbExtras]`, `[LoanCount]`, `[Loaned]`, `[OriginalTitle]`,
`[Picture]`, `[PictureStatus]`, `[Producer]`, `[Rating]`, `[Resolution]`, `[Source]`,
`[Subtitles]`, `[Title]`, `[TranslatedTitle]`, `[URL]`, `[UserRating]`, `[VideoBitrate]`,
`[VideoFormat]`, `[Writer]`, `[Year]`.

You can also use the names of the program, such as `[file_path]`.

Your **custom fields** use their tag: `[Shelf]`. Numbers, dates and yes/no fields compare as such.

Values that an import kept without a field cannot be searched here. Turn them into a custom field
first.

**Collection** details:
`[Favorite]`, `[Watchlist]`, `[Wishlist]`, `[Viewings]`, `[LastViewed]`, `[DueDate]`,
`[Overdue]`, `[Edition]`, `[CopyType]`, `[Shelf]`, `[Box]`, `[Franchise]`,
`[Installment]`, `[BoxSet]`, `[AlternateTitles]`, `[Acquired]`, `[Seller]`, `[Price]`,
`[Value]`, `[Currency]`, `[Review]`.
If a custom field has the same tag, `[Shelf]` is your custom field and `[@Shelf]` is the detail.

**Extras** fields:
`[ENumber]`, `[EChecked]`, `[ETag]`, `[ETitle]`, `[ECategory]`, `[EURL]`,
`[EDescription]`, `[EComments]`, `[ECreatedBy]`, `[EPictureStatus]`, `[EPicture]`.

### Search the Extras

A comparison with an Extras field matches when at least one Extra matches:
`[ETitle] <-- "trailer"`. Two comparisons may match two different Extras. Use `any` for one
Extra that matches both:

```text
any([ECategory] = "Trailer" and [EChecked])
```

- `all(…)` needs at least one Extra, and every Extra must match.
- `none(…)` also matches movies without Extras.
- `count(…)` is a number. `count() = 0` finds movies without Extras.

## Mistakes and limits

A message says what is wrong and at which character. An expression can have 2,000 characters, 500
parts and 30 levels of brackets. `(eval)` can be used 5 levels deep. A search stops with a message
after 3 seconds of work, and one regular expression after 1 second.

Guests and readers on the web search only what they can see. Favorites, viewings, folders and
other private details are empty for them.

## Differences from Ant Movie Catalog

These differences are deliberate.

- Accents matter in comparisons. The original ignores them. Use `plain()` on both sides.
- `[Size]` is a number when it holds one number. The original compares it as text, and `[Size] > 650`
  there misses a size of 1000.
- An empty number never matches `<` or `>`. The original compares it as text.
- `2014-09-20` without quotes is a date. The original calculates 1985.
- Dates in text look like `2014-09-20`. The original uses the format of Windows. Years need four
  digits.
- A date minus a date gives days.
- An empty number in a calculation has no result. The original joins it as text.
- A division by zero has no result. The original shows an error for each movie.
- A mistake such as `[Title] and [Year]` gives a message. The original finds nothing.
- `<--` also looks in numbers and dates: `[Year] <-- "19"`.
- Large numbers do not overflow. Hexadecimal numbers such as `$FF` are not read.
- A regular expression that calls itself, such as `(?R)`, is refused.
- `[PictureStatus]` holds English texts in every language.

## Changes since version 0.9.3

Saved filters give the same results, except in these cases, which were wrong before:

- `"20/09/2014"` and `"2014-9-5"` are dates when you compare them with a date field.
- Full Windows paths can be pasted without doubled backslashes.
- `[Size]` and `[Framerate]` hold their text when it is not one number, such as `700+699`.
- Custom number fields read a decimal comma.
