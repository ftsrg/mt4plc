METHOD Test2
VAR_INPUT
END_VAR

CoUnit.TEST('Test2');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.DecimalValue := 15;

// Act
sut();

// Assert: Outputs
AssertEquals_STRING('F', sut.HexString, 'Test2 failed for HexString');

CoUnit.TEST_FINISHED();

END_METHOD
