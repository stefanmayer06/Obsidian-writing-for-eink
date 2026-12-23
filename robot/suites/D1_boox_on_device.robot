*** Settings ***
Documentation       A whole notebook is read on a Boox, by the Boox: Ink Notebook runs in Obsidian playing a Boox
...                 (Android, tablet layout, e-ink, instant ink with the Bridge) and reads handwriting with its
...                 real model. Writing must not lag meanwhile, every page must become text, and nothing may be
...                 sent. The last part does it again while other programs keep the processors busy, as a rough
...                 stand-in for a slower device.
...
...                 The processor is this computer's: how long a Boox takes per line only a Boox can say.
Resource            ../resources/common.resource
Library             InkNotebook
Library             OnDevice
Suite Setup         Open A Boox That Reads Handwriting
Suite Teardown      Run Keywords    Leave Processors Alone    AND    Bring The Network Back    AND    Close Test Environment
Test Teardown       Finish Test
Test Timeout        6 minutes
Test Tags           boox    instant-ink    on-device


*** Test Cases ***
It Is A Boox Without An Azure Key
    ${info}=    Get Environment Info
    Should Be True    ${info}[android] and ${info}[mobile]
    JavaScript Should Be True    /NoteAir/.test(navigator.userAgent) && document.body.classList.contains('ink-eink')
    JavaScript Should Be True    __t.plugin().settings.azureKey === '' && __t.plugin().localOcr.installed
    Firmware Should Draw

Handwriting Is Read While The Pen Writes, And The Pen Does Not Wait
    Start Measuring Pen Moves
    Start Measuring Pen Delay
    Start Measuring Blocks
    ${before}=    Get Firmware Request
    ${written}=    Write Text With The Pen    ${PAGES}[0][:6]
    ${stats}=    Get Reading Stats
    Log    ${stats}[lines] readings while ${written}[strokes] strokes were written    console=True
    Should Be True    ${stats}[lines] >= 3    read during the writing
    The Pen Should Not Lag    delay=40    block=200
    ${m}=    Firmware Should Draw
    Should Be Equal As Integers    ${m}[missed]    ${before}[missed]    the firmware drew every stroke
    Page Should Have    strokes=${written}[strokes]
    Put Text On Page    1    ${PAGES}[0][6:]    first=6
    Wait Until Everything Is Read
    Take Screenshot    boox-ink-page

The Text Page Is There At Once
    ${ms}=    Time Flipping To Text Page
    Log    the text page opened after ${ms} ms    console=True
    Should Be True    ${ms} < 1500
    ${accuracy}=    Get Accuracy    ${PAGES}[0]    ${TEXT}
    Should Be True    ${accuracy}[chars] >= 95
    Sleep    1s    the e-ink look settles
    Take Screenshot    boox-text-page

A Whole Notebook Becomes Text
    [Documentation]    Six pages nobody has read yet, as if the notebook came from another device.
    Put The Notebook On Its Pages
    Read The Whole Notebook    opens=5000    block=400
    Remove Notices
    Take Screenshot    boox-notebook-text
    Scroll Text Page To The End
    Take Screenshot    boox-notebook-text-end

On A Slower Device The Notebook Becomes Text Too
    [Documentation]    Three other programs for each core. The model and the window get a fraction of the time.
    [Tags]    perf
    [Setup]    Keep Processors Busy    3
    Read The Whole Notebook    opens=8000    block=1000
    [Teardown]    Run Keywords    Leave Processors Alone    AND    Finish Test

Nothing Is Read Again After Android Ended The App
    [Documentation]    Another app is opened right after the reading, and Android ends Obsidian without a warning.
    Show The Ink Page
    Put Text On Page    6    ${{ ['This is read just before', 'another app is opened.'] }}    first=10    seed=8
    Wait Until Everything Is Read
    JavaScript Should Be True    __t.plugin().ocr.cacheDirty    what was just read is not saved yet
    Leave The App
    Console Should Be Clean
    Restart Obsidian    killed=${True}
    Watch Requests
    ${again}=    Sync Ink Page Again    ${INK}
    Should Be Equal As Integers    ${again}[pending]    0
    Should Be Equal As Integers    ${again}[lines]    0    everything was remembered
    Open File    ${INK}
    Firmware Should Draw

The Pen Does Not Wait While The Whole Notebook Is Read
    Write While The Notebook Is Read    delay=40    block=400

On A Slower Device The Pen Does Not Wait Longer Because Of The Reading
    [Documentation]    Compared with writing on the same busy device while nothing is read.
    [Tags]    perf
    [Setup]    Keep Processors Busy    3
    Write While The Notebook Is Read    delay=150    block=1000
    [Teardown]    Run Keywords    Leave Processors Alone    AND    Finish Test

Somebody's Real Handwriting Is Read
    [Documentation]    ``--variable INK_LINES:lines.json``: real pen strokes, which are not part of the repository.
    Skip If    not $INK_LINES    no real pen strokes given (INK_LINES)
    ${path}=    Open Ink Page
    ${text}=    Text Page Of    ${path}
    ${lines}=    Put Real Handwriting On Page    1    ${INK_LINES}
    Wait Until Everything Is Read
    Take Screenshot    boox-real-ink
    Time Flipping To Text Page
    ${accuracy}=    Get Accuracy    ${lines}    ${text}
    Log    real handwriting read correctly: ${accuracy}    console=True
    Should Be True    ${accuracy}[chars] >= 80
    Take Screenshot    boox-real-text

Nothing Left The Device
    No Request Should Have Been Made
    Azure Request Count Should Be    0

No Errors In Obsidian
    Console Should Be Clean


*** Variables ***
${INK_LINES}    ${EMPTY}


*** Keywords ***
Open A Boox That Reads Handwriting
    Open Test Environment    boox
    Use Recognition On This Device
    ${cut}=    Cut The Network
    Log    the network is ${{ 'gone' if $cut else 'watched' }}    console=True
    Watch Requests
    ${path}=    Open Ink Page
    VAR    ${INK}    ${path}    scope=SUITE
    ${text}=    Text Page Of    ${path}
    VAR    ${TEXT}    ${text}    scope=SUITE
    ${pages}=    Get Notebook Text
    VAR    ${PAGES}    ${pages}    scope=SUITE

The Pen Should Not Lag
    [Documentation]    ``delay``: how long (ms) 95% of the pen's events may wait at most; ``block``: the window.
    [Arguments]    ${delay}    ${block}    ${while_reading}=${False}
    ${cost}=    Stop Measuring Pen Moves
    ${waits}=    Stop Measuring Pen Delay    ${while_reading}
    Should Be True    ${waits}[n] > 300    enough of the pen's events: ${waits}[n]
    ${longest}=    Get Longest Block
    Log    ${waits}[n] pen events: handled in ${{ round($cost['median'], 2) }} ms, waited ${waits}[median] ms (95% under ${waits}[p95], longest ${waits}[max]); longest block ${longest} ms    console=True
    Should Be True    ${cost}[median] < 1    ${cost}
    Should Be True    ${waits}[p95] < ${delay}    ${waits}
    Should Be True    ${longest} < ${block}    the window was blocked for ${longest} ms

Put The Notebook On Its Pages
    Show The Ink Page
    FOR    ${i}    IN RANGE    1    6
        Put Text On Page    ${{ $i + 1 }}    ${PAGES}[${i}]    seed=${{ $i + 1 }}
    END

Read The Whole Notebook
    [Documentation]    Forgets what was read, flips to the text page and waits until all of it is there.
    [Arguments]    ${opens}    ${block}
    Show The Ink Page
    Forget What Was Read
    Start Measuring Blocks
    ${ms}=    Time Flipping To Text Page
    ${seconds}=    Wait Until Notebook Is Text    ${INK}
    ${stats}=    Get Reading Stats
    ${longest}=    Get Longest Block
    ${accuracy}=    Get Accuracy    ${PAGES}    ${TEXT}
    Log    ${stats}[lines] lines, ${stats}[each] ms each: opened after ${ms} ms, complete after ${{ round($ms / 1000 + $seconds, 1) }} s; longest block ${longest} ms; right: ${accuracy}    console=True
    Should Be True    ${stats}[lines] >= 56    every line was read here
    Should Be True    ${ms} < ${opens}    the text page does not wait for all of it
    Should Be True    ${accuracy}[chars] >= 95 and ${accuracy}[words] >= 90
    ${pictures}=    Count Matches In Vault File    ${TEXT}    ink-status|ink-figure
    Should Be Equal As Integers    ${pictures}    0    nothing is left as a picture
    ${queue}=    Get Transcription Queue
    Should Be Empty    ${queue}
    Should Be True    ${longest} < ${block}    the window was blocked for ${longest} ms

Write While The Notebook Is Read
    [Arguments]    ${delay}    ${block}
    Show The Ink Page
    ${last}=    Add Page
    Go To Page    ${last}
    Wait Until Everything Is Read
    Start Measuring Pen Delay
    Write Text With The Pen    ${{ ['This page is written'] }}    rest=0s
    ${quiet}=    Stop Measuring Pen Delay
    Log    nothing is read: ${quiet}    console=True
    Forget What Was Read
    Read All Pages In The Background
    Start Measuring Pen Moves
    Start Measuring Pen Delay
    Start Measuring Blocks
    Write Text With The Pen    ${{ ['while all the others', 'are being read'] }}    first=2    rest=0s
    The Pen Should Not Lag    ${delay}    ${block}    while_reading=${True}
    Wait Until Everything Is Read    240s

Read All Pages In The Background
    [Documentation]    As when a notebook is opened: Ink Notebook reads ahead what was never read.
    Evaluate JavaScript    () => { __t.plugin().readAhead(__t.view().file, 0, true); return true; }
    Wait Until JavaScript Is True    __t.plugin().localOcr.stats.lines > 0    30s    message=the reading to begin

Scroll Text Page To The End
    ${at}=    Evaluate JavaScript
    ...    () => { const e = [...document.querySelectorAll('.workspace-leaf.mod-active .markdown-preview-view, .workspace-leaf.mod-active .cm-scroller')].find((x) => x.clientHeight > 0 && x.scrollHeight > x.clientHeight); e.scrollTop = e.scrollHeight; return e.scrollTop; }
    Should Be True    ${at} > 0    the text page scrolls
    Sleep    0.8s

Show The Ink Page
    ${type}=    Get View Type
    IF    $type == 'markdown'    Flip To Ink Page
