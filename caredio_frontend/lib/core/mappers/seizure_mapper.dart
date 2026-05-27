class SeizureMapper {
  static String categoryToApi(String? value) {
    switch (value) {
      case '경련성':
        return 'CONVULSIVE';

      case '비경련성':
        return 'NON_CONVULSIVE';

      default:
        return 'UNKNOWN';
    }
  }

  static String categoryFromApi(String? value) {
    switch (value) {
      case 'CONVULSIVE':
        return '경련성';

      case 'NON_CONVULSIVE':
        return '비경련성';

      default:
        return '잘 모르겠음';
    }
  }

  static String intensityToApi(String? value) {
    switch (value) {
      case '가벼움':
        return 'MILD';

      case '중간':
        return 'MODERATE';

      case '심함':
        return 'SEVERE';

      default:
        return 'UNCERTAIN';
    }
  }

  static String intensityFromApi(String? value) {
    switch (value) {
      case 'MILD':
        return '가벼움';

      case 'MODERATE':
        return '중간';

      case 'SEVERE':
        return '심함';

      default:
        return '확실하지 않음';
    }
  }
}
