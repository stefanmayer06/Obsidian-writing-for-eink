*** Settings ***
Documentation       When handwriting recognition fails or is not set up: what the text page says, the queue of
...                 pages waiting, and transcribing them once Azure answers again.
Resource            ../resources/common.resource
Library             InkNotebook
Suite Setup         Open Environment With An Ink Page
Suite Teardown      Close Test Environment
Test Teardown       Finish Test
Test Timeout        2 minutes
Test Tags           core    transcription    errors


*** Test Cases ***
Nothing Waiting Says So
    Run Command    ink-notebook:process-queue
    Notice Should Appear    No pages are waiting for transcription.

A Failing Azure Leaves A Note On The Text Page And Queues The Page
    Configure Azure    mode=500
    ${text}=    Flip To Text Page
    ${md}=    Vault File Should Contain    ${text}    Handwriting recognition failed    timeout=10s
    Should Contain    ${md}    it will be retried automatically
    ${queue}=    Get Transcription Queue
    List Should Contain Value    ${queue}    ${INK}

The Waiting Pages Are Transcribed Once Azure Answers Again
    ${responses}=    Evaluate    [["Hello again"]]
    Configure Azure    responses=${responses}
    Run Command    ink-notebook:process-queue
    Notice Should Appear    transcribed 1 waiting page    timeout=10s
    ${md}=    Vault File Should Contain    ${TEXT}    Hello again
    Should Not Contain    ${md}    [!ink-status]
    ${queue}=    Get Transcription Queue
    Should Be Empty    ${queue}

A Wrong Azure Key Says So On The Text Page
    Configure Azure    mode=401
    Flip To Ink Page
    Write Word    100    300    160    30
    Run Command    ink-notebook:transcribe-now
    ${md}=    Vault File Should Contain    ${TEXT}    Handwriting recognition failed    timeout=10s
    Log    ${md}
    [Teardown]    Run Keywords    Configure Azure    AND    Finish Test

Without Recognition Set Up The Handwriting Is Shown As A Picture
    Set Plugin Settings    azureKey=${EMPTY}    azureEndpoint=${EMPTY}
    ${path}=    Open Ink Page
    Write Word    100    150
    ${text}=    Flip To Text Page
    ${md}=    Vault File Should Contain    ${text}    Handwriting is shown as a picture
    ${queue}=    Get Transcription Queue
    Should Not Contain    ${queue}    ${path}    nothing to wait for
    Azure Request Count Should Be    0
    [Teardown]    Run Keywords    Set Plugin Settings    azureKey=test-key    azureEndpoint=${AZURE URL}
    ...    AND    Finish Test

No Errors In Obsidian
    Console Should Be Clean    Simulated failure    Access denied    401    500


*** Keywords ***
Open Environment With An Ink Page
    Open Test Environment
    ${path}=    Open Ink Page
    VAR    ${INK}    ${path}    scope=SUITE
    ${text}=    Text Page Of    ${path}
    VAR    ${TEXT}    ${text}    scope=SUITE
    Write Word    100    150
