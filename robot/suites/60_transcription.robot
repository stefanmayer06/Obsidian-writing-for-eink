*** Settings ***
Documentation       Flipping to the text page: the handwriting is transcribed (by the mock Azure, which really
...                 looks at the images it gets), paragraphs, lists, links, text boxes and live figures. Back
...                 to the ink page; typed notes shown and edited on the ink page.
Resource            ../resources/common.resource
Library             InkNotebook
Suite Setup         Open Environment With A Written Page
Suite Teardown      Close Test Environment
Test Teardown       Finish Test
Test Timeout        2 minutes
Test Tags           core    transcription


*** Test Cases ***
Flipping Opens The Transcribed Text Page In The Same Tab
    ${path}=    Flip To Text Page
    Should Be Equal    ${path}    ${TEXT}
    ${md}=    Vault File Should Contain    ${TEXT}    The quick brown
    Log    ${md}
    Take Screenshot    text-page

Paragraph Lines Are Joined
    Vault File Should Contain    ${TEXT}    The quick brown fox jumps

The List Is Recognised
    Vault File Should Contain    ${TEXT}    - milk\n- eggs

The Handwritten Link Is Transcribed
    Vault File Should Contain    ${TEXT}    Call [[Welcome]]

The Typed Text Box Is Included
    Vault File Should Contain    ${TEXT}    See [[Welcome]] for details

The Diagram Is A Live Figure Block
    Vault File Should Match    ${TEXT}
    ...    ```ink-figure\\narea: [A-Za-z0-9]+\\nfile: Ink/Attachments/.+\\.ink\\.md\\nwidth: \\d+\\nlabels: Start\\n```

The Diagram Area And The Handwritten Link Are Stored In The Ink Page
    ${header}=    Get Ink Header    ${INK}
    Length Should Be    ${header}[regions]    1
    ${links}=    Evaluate    list($header['handLinks'].values())
    List Should Contain Value    ${links}    [[Welcome]]

The Figure Is Drawn On The Text Page
    ${figure}=    Get Figure Pixels
    Should Be True    ${figure}[w] > 100    ${figure}
    Should Be True    ${figure}[dark] > 200    ${figure}

One Recognition Request Per Writing Area
    Azure Request Count Should Be    2

The Ink Bookmark Goes Back To The Ink Page In The Same Tab
    Click In Active Leaf    .ink-bookmark-ink
    ${path}=    Wait For View    ink-notebook
    Should Be Equal    ${path}    ${INK}
    ${links}=    Get Hand Link Count
    Should Be Equal As Integers    ${links}    1    the handwritten link has a link button

Typed Notes Of The Text Page Show On The Ink Page
    Append To Vault File    ${TEXT}    \nTyped on the text page with a [[Welcome]] link.\n
    ${shown}=    Show Notes Panel
    Should Contain    ${shown}    Typed on the text page

Notes Edited On The Ink Page Go To The Text Page
    Click In Active Leaf    .ink-notes-panel .ink-notes-btn
    Fill Input    .workspace-leaf.mod-active .ink-notes-input
    ...    Typed on the text page with a [[Welcome]] link.\n\nAdded on the ink page.
    Click In Active Leaf    .ink-notes-panel .ink-notes-btn
    ${md}=    Vault File Should Contain    ${TEXT}    Added on the ink page.
    Should Contain    ${md}    %% ink-notebook:start %%    the transcript is kept
    [Teardown]    Run Keywords    Run Keyword And Ignore Error
    ...    Click In Active Leaf    .ink-notes-panel button[aria-label='Close']    AND    Finish Test

No Errors In Obsidian
    Console Should Be Clean


*** Keywords ***
Open Environment With A Written Page
    Open Test Environment
    ${path}=    Open Ink Page
    VAR    ${INK}    ${path}    scope=SUITE
    ${text}=    Text Page Of    ${path}
    VAR    ${TEXT}    ${text}    scope=SUITE
    Write Sample Page
    ${responses}=    Evaluate    [["The quick brown", "fox jumps", "- milk", "- eggs", "Call [[Welcome]]"], ["Start"]]
    Configure Azure    responses=${responses}
