METHOD Test_OpenMethod
VAR_INPUT
END_VAR
VAR
    accepted : BOOL;
END_VAR

CoUnit.TEST('Test_OpenMethod');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);

// Open to 70 % and run one cycle
accepted := sut.Open(Pct := 70);
AssertEquals_BOOL(TRUE, accepted, 'Test_OpenMethod failed for Open(70)');
sut();
AssertEquals_INT(70, sut.Position, 'Test_OpenMethod failed for Position');

// Lower bound is accepted
accepted := sut.Open(Pct := 0);
AssertEquals_BOOL(TRUE, accepted, 'Test_OpenMethod failed for Open(0)');

// Above the range is rejected
accepted := sut.Open(Pct := 120);
AssertEquals_BOOL(FALSE, accepted, 'Test_OpenMethod failed for Open(120)');

CoUnit.TEST_FINISHED();

END_METHOD
