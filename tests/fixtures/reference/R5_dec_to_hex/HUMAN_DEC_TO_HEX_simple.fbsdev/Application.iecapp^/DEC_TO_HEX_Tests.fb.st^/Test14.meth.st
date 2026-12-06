METHOD Test14
VAR_INPUT
END_VAR

CoUnit.TEST('Test14');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.DecimalValue := 268435455;

// Act
sut();

// Assert: Outputs
AssertEquals_STRING('FFFFFFF', sut.HexString, 'Test14 failed for HexString');

CoUnit.TEST_FINISHED();

END_METHOD
