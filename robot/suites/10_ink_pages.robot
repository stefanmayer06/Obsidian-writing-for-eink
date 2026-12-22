*** Settings ***
Documentation       New ink pages: their name, the text page that goes with them, paper and toolbar. Ink pages
...                 for notes that exist, daily notes, pairs whose names do not match, choosing the folder.
Resource            ../resources/common.resource
Library             InkNotebook
Suite Setup         Open Test Environment
Suite Teardown      Close Test Environment
Test Teardown       Finish Test
Test Timeout        2 minutes
Test Tags           core    ink-pages


*** Test Cases ***
A New Page Suggests The Date And Time As Its Name
    ${name}=    Get Suggested Page Name
    Should Match Regexp    ${name}    ^Ink \\d{4}-\\d\\d-\\d\\d \\d{4}$

A New Page Gets The Name You Type
    ${path}=    Create Ink Page    Lecture notes
    Should Be Equal    ${path}    Ink/Attachments/Lecture notes.ink.md
    VAR    ${LECTURE}    ${path}    scope=SUITE

The Text Page Sits In The Folder And Links To The Ink Page
    ${facts}=    Get Ink Page Facts    ${LECTURE}
    Should Be Equal    ${facts}[textPath]    Ink/Lecture notes.md
    Should Match Regexp    ${facts}[text]    ink-drawing: "\\[\\[Ink/Attachments/Lecture notes\\.ink\\]\\]"

The Ink Page Links Back And Is Marked As Ink Page
    ${fm}=    Get Frontmatter    ${LECTURE}
    Should Be Equal As Integers    ${fm}[ink-notebook]    1
    Should Contain    ${fm}[ink-text]    [[Ink/Lecture notes

A New Page Is One A4 Page Of Ruled Paper
    ${facts}=    Get Ink Page Facts    ${LECTURE}
    Should Be Equal As Integers    ${facts}[pages]    1
    Should Be Equal As Integers    ${facts}[size][0]    1000
    Should Be Equal As Integers    ${facts}[size][1]    1414
    Should Be Equal    ${facts}[paper]    lined

The Toolbar Shows The Tools And The Page Number
    ${facts}=    Get Ink Page Facts    ${LECTURE}
    Should Be True    ${facts}[toolbar]
    Should Be Equal    ${facts}[pageLabel]    1 / 1

A Note That Is Its Own Ink Page Is Split Into A Pair When Flipped
    [Documentation]    Earlier versions kept the ink in the note itself; flipping it gives Name.md and
    ...    Attachments/Name.ink.md, and links to the name lead to the text page.
    Copy Fixture To Vault    notes/own-ink-page.md    Days/2026-01-02.md
    Create Vault File    Days/Diary.md    Yesterday: [[2026-01-02]]\n
    Open File    Days/2026-01-02.md    view_type=ink-notebook
    Flip To Text Page
    Vault File Should Exist    Days/Attachments/2026-01-02.ink.md
    Active File Should Be    Days/2026-01-02.md
    ${ink}=    Get Ink Page Of    Days/2026-01-02.md
    Should Be Equal    ${ink}    Days/Attachments/2026-01-02.ink.md
    ${strokes}=    Count Strokes In File    Days/Attachments/2026-01-02.ink.md
    Should Be True    ${strokes} > 0
    ${diary}=    Read Vault File    Days/Diary.md
    Should Be Equal    ${diary}    Yesterday: [[2026-01-02]]\n
    ${target}=    Get Link Target    2026-01-02    Days/Diary.md
    Should Be Equal    ${target}    Days/2026-01-02.md

Pairs Whose Names Do Not Match Are Matched Up After Asking
    Copy Fixture To Vault    notes/mismatched-ink-page.md    Days/2026-01-03.md
    Copy Fixture To Vault    notes/mismatched-text-page.md    Days/2026-01-03 (text).md
    Create Vault File    Days/Links.md    See [[2026-01-03 (text)]] and [[2026-01-03]].\n
    Sleep    1s    the metadata cache reads the new files
    Run Command    ink-notebook:match-up-pages
    ${dialog}=    Get Text    .ink-confirm
    Should Contain    ${dialog}    Days/2026-01-03 (text).md → Days/2026-01-03.md
    Click    .ink-confirm button:text-is("Rename")
    Vault File Should Exist    Days/Attachments/2026-01-03.ink.md
    Wait Until Keyword Succeeds    5s    0.2s
    ...    Vault File Should Contain    Days/2026-01-03.md    Typed.
    ${ink}=    Get Ink Page Of    Days/2026-01-03.md
    Should Be Equal    ${ink}    Days/Attachments/2026-01-03.ink.md
    Vault File Should Contain    Days/Links.md    See [[2026-01-03]] and [[2026-01-03]].

A Note Gets An Ink Page Next To It And Keeps Its Text
    Create Vault File    Days/Meeting.md    ---\ntags: [meeting]\n---\n# Meeting\n\n- budget\n
    Open File    Days/Meeting.md
    Run Command    ink-notebook:add-ink-to-note
    Wait For View    ink-notebook    Days/Attachments/Meeting.ink.md
    ${ink}=    Get Ink Page Of    Days/Meeting.md
    Should Be Equal    ${ink}    Days/Attachments/Meeting.ink.md
    ${text}=    Read Vault File    Days/Meeting.md
    Should Match Regexp    ${text}    \# Meeting\\n\\n- budget\\n\\n%% ink-notebook:start %%
    Should Contain    ${text}    tags:

A Plain Note Opened In A Tab Showing An Ink Page Is Left Alone
    Open File    Days/Attachments/Meeting.ink.md
    Create Vault File    Days/Plain.md    \# Plain\n\nimportant text\n
    Open File    Days/Plain.md    view_type=markdown
    Open File    Welcome.md
    Sleep    0.8s
    ${text}=    Read Vault File    Days/Plain.md
    Should Be Equal    ${text}    \# Plain\n\nimportant text\n

A Note With The Ink Notebook Property And Text Keeps Its Text
    Create Vault File    Days/Shopping.md    ---\nink-notebook: 1\n---\n# Shopping\n\n- milk\n
    Get Frontmatter    Days/Shopping.md
    Open File    Days/Shopping.md    view_type=ink-notebook
    Wait For Element    .workspace-leaf.mod-active .ink-typed-note
    Evaluate JavaScript    __t.view().save()
    Vault File Should Contain    Days/Shopping.md    - milk
    Click    .workspace-leaf.mod-active .ink-typed-note button:text("Keep the text")
    Wait For View    ink-notebook    Days/Attachments/Shopping.ink.md
    Vault File Should Contain    Days/Shopping.md    - milk
    Wait Until Keyword Succeeds    5s    0.2s    Frontmatter Should Be Paired    Days/Shopping.md
    ${ink}=    Get Ink Page Of    Days/Shopping.md
    Should Be Equal    ${ink}    Days/Attachments/Shopping.ink.md

A New Daily Note Gets An Ink Page That Opens To Write On
    Set Plugin Settings    dailyInk=open
    ${today}=    Use Daily Notes    Journal
    Run Command    daily-notes
    ${ink}=    Wait For Ink Page In    Journal/Attachments/
    ${paired}=    Get Ink Page Of    ${today}
    Should Be Equal    ${ink}    ${paired}
    Run Command    daily-notes
    Sleep    2.5s    opening it again makes no second ink page
    ${ink files}=    Get Vault Files    ^Journal/Attachments/.*\\.md$
    Length Should Be    ${ink files}    1
    Open File    Welcome.md
    Run Command    ink-notebook:open-today-ink
    Wait For View    ink-notebook    ${ink}
    [Teardown]    Stop Daily Notes And Finish

Asking For The Folder Offers A New One And Puts The Page There
    Set Plugin Settings    pageLocation=ask
    Run Command    ink-notebook:new-page
    Fill Input    .prompt-input    Projects/New one
    Sleep    0.3s
    ${offered}=    Get Text    .suggestion-item.is-selected
    Should Be Equal    ${offered}    New folder: Projects/New one
    Click    .suggestion-item.is-selected
    ${ink}=    Wait For View    ink-notebook    matching=^Projects/New one/Attachments/.+\\.ink\\.md$
    ${text}=    Text Page Of    ${ink}
    Vault File Should Exist    ${text}
    Should Match Regexp    ${text}    ^Projects/New one/[^/]+\\.md$
    [Teardown]    Run Keywords    Set Plugin Settings    pageLocation=fixed    AND    Finish Test

No Errors In Obsidian
    Console Should Be Clean


*** Keywords ***
Frontmatter Should Be Paired
    [Arguments]    ${path}
    ${fm}=    Get Frontmatter    ${path}
    Dictionary Should Not Contain Key    ${fm}    ink-notebook
    Dictionary Should Contain Key    ${fm}    ink-drawing

Stop Daily Notes And Finish
    Run Keyword And Ignore Error    Stop Using Daily Notes
    Run Keyword And Ignore Error    Set Plugin Settings    dailyInk=off
    Finish Test
