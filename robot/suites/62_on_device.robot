*** Settings ***
Documentation       Handwriting recognition on this device, with its real model instead of the mock Azure: choosing
...                 it in the settings, its one download, reading a page, reading only what changed, drawings, and
...                 that nothing is sent anywhere. Azure stays the default and can be chosen again.
...
...                 The handwriting is a script font. ``robot/bin/run --offline`` runs it without any network.
Resource            ../resources/common.resource
Library             InkNotebook
Library             OnDevice
Suite Setup         Open Test Environment
Suite Teardown      Run Keywords    Stop Serving Handwriting Model    AND    Bring The Network Back    AND    Close Test Environment
Test Teardown       Finish Test
Test Timeout        3 minutes
Test Tags           core    transcription    on-device


*** Test Cases ***
Azure Is The Default And No Model Is Downloaded Unasked
    ${engine}=    Get Plugin Setting    recognition
    Should Be Equal    ${engine}    azure
    JavaScript Should Be True    !__t.plugin().localOcr.installed
    ${models}=    Models In The Plugin Folder
    Should Be Empty    ${models}

Choosing This Device In The Settings Replaces Azure's Settings With Its Own
    Set Plugin Settings    azureKey=${EMPTY}    azureEndpoint=${EMPTY}
    Watch Requests
    Open Ink Notebook Settings
    Choose In Setting    Read handwriting with    local
    Wait For Element    .mod-settings .setting-item-name:text-is("Handwriting model")
    ${names}=    Get Setting Names
    List Should Contain Value    ${names}    Language of your notes
    List Should Not Contain Value    ${names}    Azure key
    Show Setting    Read handwriting with
    Take Screenshot    on-device-settings-download

A Damaged Download Is Refused
    Serve Handwriting Model    damaged=${True}
    Open Ink Notebook Settings
    Click Button In Setting    Handwriting model    Download (11 MB)
    Notice Should Appear    damaged    timeout=20s
    JavaScript Should Be True    !__t.plugin().localOcr.installed
    ${models}=    Models In The Plugin Folder
    Should Be Empty    ${models}

One Download Brings The Model To The Device
    Serve Handwriting Model
    Open Ink Notebook Settings
    Click Button In Setting    Handwriting model    Download (11 MB)
    Notice Should Appear    Handwriting is now read on this device.    timeout=20s
    Wait For Element    .mod-settings .setting-item:has(.setting-item-name:text-is("Handwriting model")) button:text-is("Remove")
    ${models}=    Models In The Plugin Folder
    Length Should Be    ${models}    1
    ${downloads}=    Get Model Downloads
    Should Be Equal As Integers    ${downloads}    2    the damaged one and this one
    ${requests}=    Get Requests
    Length Should Be    ${requests}    2    the test sees the requests Obsidian makes
    Remove Notices
    Show Setting    Read handwriting with
    Take Screenshot    on-device-settings-ready

Then The Network Is Not Needed Any More
    Stop Serving Handwriting Model
    ${cut}=    Cut The Network
    Log    the network is ${{ 'gone' if $cut else 'watched' }}    console=True
    Watch Requests

A Page Is Read While The Pen Rests
    ${path}=    Open Ink Page
    VAR    ${INK}    ${path}    scope=SUITE
    ${text}=    Text Page Of    ${path}
    VAR    ${TEXT}    ${text}    scope=SUITE
    ${pages}=    Get Notebook Text
    VAR    ${PAGE}    ${pages}[0]    scope=SUITE
    Put Text On Page    1    ${PAGE}
    Wait Until Everything Is Read
    ${stats}=    Get Reading Stats
    Should Be Equal As Integers    ${stats}[lines]    ${{ len([l for l in $PAGE if l]) }}    every line once
    Take Screenshot    on-device-ink-page

Its Text Page Is There At Once
    ${before}=    Get Reading Stats
    ${ms}=    Time Flipping To Text Page
    Log    the text page opened after ${ms} ms    console=True
    Should Be True    ${ms} < 1500
    ${after}=    Get Reading Stats
    Should Be Equal As Integers    ${after}[lines]    ${before}[lines]    nothing was left to read
    ${accuracy}=    Get Accuracy    ${PAGE}    ${TEXT}
    Log    read correctly: ${accuracy}    console=True
    Should Be True    ${accuracy}[chars] >= 95
    Vault File Should Contain    ${TEXT}    We talked about the new release and what still has to be done
    Vault File Should Match    ${TEXT}    ^- send the plan to the team\\n- write a short test
    Take Screenshot    on-device-text-page

Only The Line That Changed Is Read Again
    Flip To Ink Page
    Wait Until Everything Is Read
    ${before}=    Get Reading Stats
    Put Text On Page    1    ${{ ['One more line for this page.'] }}    first=15    seed=7
    Wait Until Everything Is Read
    ${after}=    Get Reading Stats
    Should Be True    1 <= ${after}[lines] - ${before}[lines] <= 2    ${after} after ${before}
    Time Flipping To Text Page
    Vault File Should Contain    ${TEXT}    One more line for this page.

Nothing Is Read Again After A Restart Of Obsidian
    Wait Until What Was Read Is Saved
    Restart Obsidian
    Watch Requests
    ${again}=    Sync Ink Page Again    ${INK}
    Should Be True    ${again}[installed]    the model is still there
    Should Be Equal As Integers    ${again}[pending]    0
    Should Be Equal As Integers    ${again}[lines]    0    everything was remembered

A Drawing Stays A Picture Next To Its Text
    ${path}=    Open Ink Page
    ${text}=    Text Page Of    ${path}
    VAR    @{lines}    The cell and its parts    ${EMPTY}    A cell has a wall and a center.    The drawing shows both of them.
    Put Text On Page    1    ${lines}    seed=9
    Put Cell Drawing On Page
    Wait Until Everything Is Read
    Take Screenshot    on-device-drawing-ink
    Time Flipping To Text Page
    ${accuracy}=    Get Accuracy    ${lines}    ${text}
    Should Be True    ${accuracy}[chars] >= 95
    ${figures}=    Count Matches In Vault File    ${text}    \`\`\`ink-figure
    Should Be Equal As Integers    ${figures}    1
    ${figure}=    Get Figure Pixels
    Should Be True    ${figure}[dark] > 200    ${figure}
    Take Screenshot    on-device-drawing-text

The Lasso's To Text Reads On The Device
    Flip To Ink Page
    ${texts}=    Read Selected Strokes As Text    above=200
    Should Be Equal    ${texts}    ${{ ['The cell and its parts'] }}

Nothing Was Sent Anywhere
    No Request Should Have Been Made
    Azure Request Count Should Be    0

Without The Model The Handwriting Is Shown As A Picture
    Open Ink Notebook Settings
    Click Button In Setting    Handwriting model    Remove
    Wait For Element    .mod-settings button:text-is("Download (11 MB)")
    ${models}=    Models In The Plugin Folder
    Should Be Empty    ${models}
    Close Modals
    ${path}=    Open Ink Page
    Put Text On Page    1    ${{ ['Nobody can read this now.'] }}
    ${text}=    Flip To Text Page
    Vault File Should Contain    ${text}    Handwriting is shown as a picture

Azure Can Be Chosen Again
    [Documentation]    Then other pages that are not text yet are sent as well, so every picture gets this answer.
    Bring The Network Back
    Set Plugin Settings    recognition=azure    azureKey=test-key    azureEndpoint=${AZURE URL}
    Configure Azure    fallback=${{ ['Read by Azure'] }}
    ${before}=    Get Reading Stats
    ${path}=    Open Ink Page
    Put Text On Page    1    ${{ ['Now Azure gets a picture.'] }}
    ${text}=    Flip To Text Page
    Vault File Should Contain    ${text}    Read by Azure    timeout=15s
    ${after}=    Get Reading Stats
    Should Be Equal    ${after}    ${before}    the device read nothing

No Errors In Obsidian
    Console Should Be Clean


*** Keywords ***
Models In The Plugin Folder
    ${files}=    Evaluate JavaScript
    ...    async () => (await app.vault.adapter.list(__t.plugin().manifest.dir)).files.filter((f) => f.endsWith('.pack'))
    RETURN    ${files}

Show Setting
    [Documentation]    Scrolls the settings so that this one is on top.
    [Arguments]    ${name}
    Evaluate JavaScript
    ...    (name) => { [...document.querySelectorAll('.mod-settings .setting-item-name')].find((e) => e.textContent.trim() === name).closest('.setting-item').scrollIntoView({ block: 'start' }); return true; }
    ...    ${name}
    Sleep    0.4s
