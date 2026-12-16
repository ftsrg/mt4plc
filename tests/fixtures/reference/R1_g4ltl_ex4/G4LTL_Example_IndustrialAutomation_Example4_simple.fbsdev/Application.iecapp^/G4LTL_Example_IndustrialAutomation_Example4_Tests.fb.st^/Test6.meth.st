METHOD Test6
VAR_INPUT
END_VAR

CoUnit.TEST('Test6');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.x0 := TRUE;
sut.x1 := TRUE;
sut.x2 := FALSE;
sut.x3 := TRUE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.y0, 'Test6 failed for y0');
AssertEquals_BOOL(FALSE, sut.y1, 'Test6 failed for y1');

CoUnit.TEST_FINISHED();

END_METHOD
