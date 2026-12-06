METHOD Test4
VAR_INPUT
END_VAR

CoUnit.TEST('Test4');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.DecimalValue := 31;

// Act
sut();

// Assert: Outputs
AssertEquals_STRING('1F', sut.HexString, 'Test4 failed for HexString');

CoUnit.TEST_FINISHED();

END_METHOD
