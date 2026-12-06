METHOD Test9
VAR_INPUT
END_VAR

CoUnit.TEST('Test9');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.DecimalValue := 65535;

// Act
sut();

// Assert: Outputs
AssertEquals_STRING('FFFF', sut.HexString, 'Test9 failed for HexString');

CoUnit.TEST_FINISHED();

END_METHOD
